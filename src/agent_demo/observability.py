import logging

from .config import Settings

_CONFIGURED = False


def configure(settings: Settings) -> None:
    """Set up logging (and optional OTEL tracing). Idempotent.

    Logging is what powers tool/response monitoring: the monitoring callback
    handler emits ``agent_demo.monitor`` records that this format surfaces.
    """
    global _CONFIGURED
    if not _CONFIGURED:
        logging.basicConfig(
            level=settings.log_level.upper(),
            format="%(asctime)s %(levelname)-5s %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        )
        _CONFIGURED = True
    logging.getLogger("agent_demo").setLevel(settings.log_level.upper())

    if not settings.enable_tracing:
        return
    try:
        from strands.telemetry import StrandsTelemetry

        StrandsTelemetry().setup_otlp_exporter()
    except Exception as exc:  # tracing is best-effort
        logging.getLogger(__name__).warning("Tracing setup failed: %s", exc)
