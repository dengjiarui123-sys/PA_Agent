"""Start the research prototype; preserve existing user settings."""
from pa_agent.config.paths import SETTINGS_JSON_PATH
from pa_agent.config.settings import Settings, save_settings

if __name__ == '__main__':
    if not SETTINGS_JSON_PATH.exists():
        settings = Settings()
        settings.provider.model = 'codex-cli'
        settings.provider.base_url = ''
        settings.general.last_data_source = 'ashare'
        settings.general.last_symbol = '600519'
        settings.general.last_timeframe = '1d'
        settings.general.keep_analysis = False
        save_settings(settings, SETTINGS_JSON_PATH)
    from pa_agent.main import main
    raise SystemExit(main())
