"""Tests dans Home Assistant."""

from datetime import timedelta
from pathlib import Path
import re
from unittest.mock import PropertyMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    label_registry as lr,
)
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.capteur_watch.const import (
    DATA_STARTED,
    DEFAULTS,
    DOMAIN,
    EVENT_PROBLEM,
    EVENT_RECOVERED,
)
from custom_components.capteur_watch.diagnostics import async_get_config_entry_diagnostics
from custom_components.capteur_watch.sensor import WatchedCount
from custom_components.capteur_watch.watcher import store_for

SILENT = "sensor.capteur_watch_silent_sensors"
STATELESS = "sensor.capteur_watch_sensors_without_state"
LOW = "sensor.capteur_watch_low_batteries"
WATCHED = "sensor.capteur_watch_watched_sensors"
PROBLEM = "binary_sensor.capteur_watch_problem"


@pytest.fixture
def zigbee(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain="mqtt")
    entry.add_to_hass(hass)
    return entry


def add_device(hass: HomeAssistant, owner: MockConfigEntry, name: str, *kinds: str) -> str:
    """Crée un appareil ; chaque kind vaut « domaine.classe »."""
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=owner.entry_id, identifiers={("mqtt", name)}, name=name
    )
    for kind in kinds:
        domain, device_class = kind.split(".")
        er.async_get(hass).async_get_or_create(
            domain,
            "mqtt",
            f"{name}_{device_class}",
            suggested_object_id=f"{name}_{device_class}",
            device_id=device.id,
            original_device_class=device_class,
        )
    return device.id


def report(hass: HomeAssistant, entity_id: str, value: str) -> None:
    unit = {"unit_of_measurement": "%"} if entity_id.endswith("battery") else {}
    hass.states.async_set(entity_id, value, unit)


async def setup(hass: HomeAssistant, **options: object) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Capteur Watch", options={**DEFAULTS, **options})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def forward(hass: HomeAssistant, freezer: FrozenDateTimeFactory, **delta: float) -> None:
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_flow(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], DEFAULTS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert again["reason"] == "single_instance_allowed"
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**DEFAULTS, "silent_hours": 6}
    )
    await hass.async_block_till_done()
    assert entry.options["silent_hours"] == 6


async def test_frozen_sensor(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Un capteur qui affiche encore une valeur mais ne parle plus est repéré."""
    add_device(hass, zigbee, "salon", "sensor.temperature", "sensor.battery")
    add_device(hass, zigbee, "porte", "binary_sensor.door", "sensor.battery")
    problems = async_capture_events(hass, EVENT_PROBLEM)
    recovered = async_capture_events(hass, EVENT_RECOVERED)
    for entity in ("sensor.salon_battery", "sensor.porte_battery"):
        report(hass, entity, "90")
    report(hass, "sensor.salon_temperature", "19")
    report(hass, "binary_sensor.porte_door", "off")
    await setup(hass)
    assert hass.states.get(SILENT).state == "unknown"
    await forward(hass, freezer, minutes=16)
    assert hass.states.get(WATCHED).state == "2"
    assert hass.states.get(WATCHED).attributes["entities"] == [
        "binary_sensor.porte_door",
        "sensor.salon_temperature",
    ]
    assert "entities" in WatchedCount._unrecorded_attributes
    assert hass.states.get(PROBLEM).state == "off"
    await forward(hass, freezer, hours=20)
    # La porte n'a pas bougé, mais sa pile a donné signe de vie avec la même valeur.
    report(hass, "sensor.porte_battery", "90")
    await forward(hass, freezer, hours=5)
    assert hass.states.get(SILENT).attributes["names"] == ["salon"]
    assert hass.states.get(PROBLEM).state == "on"
    assert [event.data["kind"] for event in problems] == ["silent"]
    report(hass, "sensor.salon_temperature", "19")
    await forward(hass, freezer, minutes=6)
    assert hass.states.get(SILENT).state == "0"
    assert [event.data["name"] for event in recovered] == ["salon"]


async def test_stateless_after_grace(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    add_device(hass, zigbee, "fuite", "binary_sensor.moisture", "sensor.battery")
    report(hass, "binary_sensor.fuite_moisture", "unknown")
    report(hass, "sensor.fuite_battery", "unknown")
    await setup(hass)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": "button.capteur_watch_check_now"}, blocking=True
        )
    assert hass.states.get(STATELESS).state == "unknown"
    await forward(hass, freezer, minutes=16)
    assert hass.states.get(STATELESS).attributes["names"] == ["fuite"]


async def test_low_battery(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Les piles faibles comptent aussi pour une télécommande, qui n'est pas un capteur."""
    add_device(hass, zigbee, "bouton", "sensor.battery")
    add_device(hass, zigbee, "detecteur", "binary_sensor.battery")
    add_device(hass, zigbee, "plein", "sensor.battery")
    report(hass, "sensor.bouton_battery", "12")
    report(hass, "binary_sensor.detecteur_battery", "on")
    report(hass, "sensor.plein_battery", "80")
    await setup(hass)
    await forward(hass, freezer, minutes=16)
    state = hass.states.get(LOW)
    assert state.attributes["names"] == ["bouton", "detecteur"]
    assert state.attributes["devices"][0]["battery"] == 12
    assert hass.states.get(WATCHED).state == "0"


async def test_text_battery(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Une pile en « low / medium / high » compte comme une pile."""
    device_id = add_device(hass, zigbee, "frigo", "sensor.temperature")
    er.async_get(hass).async_get_or_create(
        "sensor",
        "mqtt",
        "0x1_battery_state_zigbee2mqtt",
        suggested_object_id="frigo_battery_state",
        device_id=device_id,
    )
    report(hass, "sensor.frigo_temperature", "4")
    hass.states.async_set("sensor.frigo_battery_state", "medium")
    await setup(hass)
    await forward(hass, freezer, minutes=16)
    assert hass.states.get(WATCHED).state == "1"
    assert hass.states.get(LOW).state == "0"
    hass.states.async_set("sensor.frigo_battery_state", "low")
    await forward(hass, freezer, minutes=6)
    assert hass.states.get(LOW).attributes["names"] == ["frigo"]


async def test_mains_and_excluded(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    add_device(hass, zigbee, "tv", "binary_sensor.motion")
    ignored = add_device(hass, zigbee, "cave", "sensor.temperature", "sensor.battery")
    for entity in ("binary_sensor.tv_motion", "sensor.cave_temperature"):
        report(hass, entity, "unavailable")
    report(hass, "sensor.cave_battery", "5")
    entry = await setup(hass, excluded_devices=[ignored])
    await forward(hass, freezer, minutes=16)
    assert hass.states.get(PROBLEM).state == "off"
    hass.config_entries.async_update_entry(entry, options={**DEFAULTS, "battery_only": False})
    await hass.async_block_till_done()
    await forward(hass, freezer, minutes=16)
    assert hass.states.get(STATELESS).attributes["names"] == ["cave", "tv"]


async def test_restart_does_not_hide_silence(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Une valeur restaurée au redémarrage n'est pas une vraie nouvelle."""
    add_device(hass, zigbee, "salon", "sensor.temperature", "sensor.battery")
    report(hass, "sensor.salon_temperature", "19")
    report(hass, "sensor.salon_battery", "90")
    entry = await setup(hass)
    await forward(hass, freezer, minutes=16)
    await forward(hass, freezer, hours=23)
    report(hass, "sensor.salon_temperature", "19")
    # Un vrai redémarrage oublie l'heure de démarrage gardée en mémoire.
    del hass.data[DATA_STARTED]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await forward(hass, freezer, hours=1)
    assert hass.states.get(SILENT).attributes["names"] == ["salon"]
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert "salon" not in str(diagnostics)
    assert await hass.config_entries.async_remove(entry.entry_id)


async def test_blueprint(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    calls = async_mock_service(hass, "notify", "test")
    add_device(hass, zigbee, "salon", "sensor.temperature", "sensor.battery")
    report(hass, "sensor.salon_temperature", "19")
    report(hass, "sensor.salon_battery", "90")
    await setup(hass)
    folder = Path(__file__).parent.parent / "blueprints/automation"
    with patch(
        "homeassistant.components.blueprint.models.DomainBlueprints.blueprint_folder",
        new_callable=PropertyMock,
        return_value=folder,
    ):
        data = {"title": "{{ titre }}", "message": "{{ message }}"}
        inputs = {"actions": [{"action": "notify.test", "data": data}]}
        path = "capteur_watch/alerte_capteur.yaml"
        config = {"automation": {"use_blueprint": {"path": path, "input": inputs}}}
        assert await async_setup_component(hass, "automation", config)
        await hass.async_block_till_done()
    await forward(hass, freezer, minutes=16)
    report(hass, "sensor.salon_battery", "15")
    await forward(hass, freezer, minutes=6)
    assert calls[0].data == {"title": "🪫 Pile faible", "message": "salon : 15 %"}
    await forward(hass, freezer, hours=25)
    assert calls[1].data["title"] == "🔇 Capteur muet"
    assert "plus de nouvelles depuis le" in calls[1].data["message"]


async def test_excluded_label(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Une étiquette posée ou retirée compte dès la vérification suivante."""
    device_id = add_device(hass, zigbee, "cave", "sensor.temperature", "sensor.battery")
    add_device(hass, zigbee, "salon", "sensor.temperature", "sensor.battery")
    for name in ("cave", "salon"):
        report(hass, f"sensor.{name}_temperature", "19")
        report(hass, f"sensor.{name}_battery", "5")
    labels = lr.async_get(hass)
    for name in ("no_watch", "sous_sol"):
        labels.async_create(name)
    devices = dr.async_get(hass)
    devices.async_update_device(device_id, labels={"no_watch", "sous_sol"})
    await setup(hass, excluded_labels=["no_watch"])
    await forward(hass, freezer, minutes=16)
    assert hass.states.get(LOW).attributes["names"] == ["salon"]
    assert hass.states.get(WATCHED).state == "1"
    devices.async_update_device(device_id, labels={"sous_sol"})
    await forward(hass, freezer, minutes=6)
    assert hass.states.get(LOW).attributes["names"] == ["cave", "salon"]


async def test_options_from_1_0(hass: HomeAssistant) -> None:
    """Les réglages enregistrés par la 1.0 se chargent toujours."""
    options = {key: value for key, value in DEFAULTS.items() if key != "excluded_labels"}
    entry = MockConfigEntry(domain=DOMAIN, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)


async def press(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.capteur_watch_check_now"}, blocking=True
    )


async def test_button_explains_the_wait(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Pendant l'attente, le bouton dit pourquoi il ne vérifie pas."""
    add_device(hass, zigbee, "salon", "sensor.temperature", "sensor.battery")
    report(hass, "sensor.salon_temperature", "19")
    report(hass, "sensor.salon_battery", "90")
    await setup(hass)
    freezer.tick(timedelta(minutes=5))
    with pytest.raises(HomeAssistantError) as error:
        await press(hass)
    assert error.value.translation_key == "waiting"
    assert error.value.translation_placeholders == {"minutes": "10"}
    assert hass.states.get(WATCHED).state == "unknown"
    await forward(hass, freezer, minutes=11)
    await press(hass)
    assert hass.states.get(WATCHED).state == "1"


async def test_options_do_not_restart_the_wait(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Changer un réglage n'est pas un redémarrage."""
    device_id = add_device(hass, zigbee, "salon", "sensor.temperature", "sensor.battery")
    add_device(hass, zigbee, "cave", "sensor.temperature", "sensor.battery")
    for name in ("salon", "cave"):
        report(hass, f"sensor.{name}_temperature", "19")
        report(hass, f"sensor.{name}_battery", "90")
    entry = await setup(hass)
    await forward(hass, freezer, minutes=16)
    assert hass.states.get(WATCHED).state == "2"
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "excluded_devices": [device_id]}
    )
    await hass.async_block_till_done()
    assert hass.states.get(WATCHED).state == "1"
    # Pendant l'attente, un changement ne la prolonge pas non plus.
    hass.data[DATA_STARTED] = dt_util.utcnow() - timedelta(minutes=10)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "silent_hours": 6})
    await hass.async_block_till_done()
    assert entry.runtime_data.minutes_left == 5


async def test_battery_edge_cases(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Les valeurs non finies (NaN/Inf) sont ignorées et « LOW » est reconnu sans casse."""
    device_id = add_device(hass, zigbee, "multicapteur", "sensor.temperature", "sensor.battery")
    er.async_get(hass).async_get_or_create(
        "sensor",
        "mqtt",
        "multicapteur_battery_aux",
        suggested_object_id="multicapteur_battery_aux",
        device_id=device_id,
        original_device_class="battery",
    )
    tuya_id = add_device(hass, zigbee, "tuya", "sensor.temperature")
    er.async_get(hass).async_get_or_create(
        "sensor",
        "mqtt",
        "0x2_battery_state_zigbee2mqtt",
        suggested_object_id="tuya_battery_state",
        device_id=tuya_id,
    )
    report(hass, "sensor.multicapteur_temperature", "20")
    report(hass, "sensor.multicapteur_battery", "nan")
    report(hass, "sensor.multicapteur_battery_aux", "15")
    report(hass, "sensor.tuya_temperature", "21")
    hass.states.async_set("sensor.tuya_battery_state", "LOW")
    await setup(hass)
    await forward(hass, freezer, minutes=16)
    state = hass.states.get(LOW)
    assert state.attributes["names"] == ["multicapteur", "tuya"]
    by_name = {item["name"]: item for item in state.attributes["devices"]}
    assert by_name["multicapteur"]["battery"] == 15.0


async def test_unload_flushes_and_cancels_delayed_save(
    hass: HomeAssistant, zigbee: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Le déchargement écrit immédiatement l'historique et annule le timer différé."""
    device_id = add_device(hass, zigbee, "salon", "sensor.temperature", "sensor.battery")
    report(hass, "sensor.salon_temperature", "19")
    report(hass, "sensor.salon_battery", "90")
    entry = await setup(hass)
    await forward(hass, freezer, minutes=16)
    watcher = entry.runtime_data
    assert watcher._store._delay_handle is not None
    # Déchargement immédiat avant l'expiration des 30 s : les données sont écrites et le timer annulé.
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert watcher._store._delay_handle is None
    saved = await store_for(hass).async_load()
    assert saved is not None and device_id in saved


async def test_lovelace_card_entity_keys_match(hass: HomeAssistant) -> None:
    """Toutes les clés d'entités référencées par la carte Lovelace existent réellement."""
    await setup(hass)
    card_path = (
        Path(__file__).parent.parent
        / "custom_components/capteur_watch/www/capteur-watch-card.js"
    )
    source = card_path.read_text(encoding="utf-8")
    referenced = set(re.findall(r'"((?:sensor|binary_sensor|button)\.[a-z0-9_]+)"', source))
    actual = {
        f"{entry.domain}.{entry.translation_key}"
        for entry in er.async_get(hass).entities.values()
        if entry.platform == DOMAIN
    }
    assert referenced, "Aucune clé d'entité trouvée dans capteur-watch-card.js"
    assert referenced <= actual

