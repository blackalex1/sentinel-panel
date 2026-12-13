import json
import logging
import backend.config
from backend.cores.xray.config_builder.builder import generate_xray_config_json, get_xray_db_readers
from backend.sentinel_core_bridge import sync_custom_xray_hysteria_bridges


def read_xray_config(config_path=None) -> dict:
    """Считывает имеющийся конфигурационный файл Xray с диска."""
    path = config_path or backend.config.XRAY_CONFIG_PATH
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logging.error(f"Failed to read Xray config from {path}: {e}")
        return {}


def parse_xray_config(raw_input) -> dict:
    """Парсит и валидирует строку или словарь конфигурации Xray."""
    if isinstance(raw_input, dict):
        config_dict = raw_input
    elif isinstance(raw_input, str):
        try:
            config_dict = json.loads(raw_input)
        except Exception as e:
            from backend.infra.i18n import t, get_lang
            raise ValueError(t("xray_config_invalid_json", lang=get_lang(), category="backend", error=e))
    else:
        from backend.infra.i18n import t, get_lang
        raise ValueError(t("xray_config_input_type_error", lang=get_lang(), category="backend"))

    if not isinstance(config_dict, dict):
        from backend.infra.i18n import t, get_lang
        raise ValueError(t("xray_config_must_be_dict", lang=get_lang(), category="backend"))

    for section in ("inbounds", "outbounds"):
        if section in config_dict and not isinstance(config_dict[section], list):
            from backend.infra.i18n import t, get_lang
            raise ValueError(t("xray_config_section_must_be_list", lang=get_lang(), category="backend", section=section))

    return config_dict


def _sync_custom_xray_hysteria_bridges(cfg_path) -> bool:
    """Synchronizes panel-managed inbound-{id}-socks bridges inside a custom xray.json via sentinel-core."""
    from backend.database import get_all_inbounds

    custom_cfg = read_xray_config(cfg_path)
    if not isinstance(custom_cfg, dict) or not custom_cfg:
        return True

    readers = get_xray_db_readers() or {}
    get_inbounds_fn = readers.get("get_all_inbounds") or get_all_inbounds
    inbounds = list(get_inbounds_fn() or [])

    res = sync_custom_xray_hysteria_bridges(json.dumps(custom_cfg), inbounds)
    if not res.get("success") or not res.get("changed"):
        return True

    updated_cfg = parse_xray_config(res.get("config", ""))
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(updated_cfg, f, indent=2)
    logging.info("Synchronized Hysteria SOCKS5 bridge(s) in custom Xray config: %s", cfg_path)
    return True


def write_xray_config(config_dict: dict = None) -> bool:
    """Записывает сгенерированный JSON конфиг в файл через sentinel-core."""
    try:
        from backend.database import get_setting
        cfg_path = backend.config.XRAY_CONFIG_PATH
        if config_dict is None:
            if get_setting("use_custom_xray_config") == "true" and cfg_path.exists():
                logging.info("Xray is using custom configuration. Syncing Hysteria SOCKS bridges only.")
                return _sync_custom_xray_hysteria_bridges(cfg_path)
            config_dict = generate_xray_config_json()

        config_dict = parse_xray_config(config_dict)
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(config_dict, f, indent=2)
        logging.info(f"Xray config rewritten to {cfg_path}")
        return True
    except Exception as e:
        logging.error(f"Failed to write Xray config: {e}")
        try:
            from backend.cores.xray.service import set_last_xray_error
            set_last_xray_error(str(e))
        except Exception:
            pass
        return False
