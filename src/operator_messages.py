"""Safe operator guidance shared by presentation layers."""


def operator_guidance(code: str, stage: str, *, write_attempted: bool = False,
                      mode: str | None = None) -> str | None:
    """Translate a stable code into a next action without using exception text."""
    if code == "DESTINATION_UNCERTAIN" or (write_attempted and code in ("EVIDENCE_FAILED", "REGISTRY_FAILED")):
        return ("Manual reconciliation required. Check the destination by Design ID and Content Hash "
                "before any further attempt.")
    if code == "INPUT_READ_ERROR":
        return "Check that the export path points to a readable JSON file."
    if code.startswith("INPUT_") or code == "PROJECTION_TOO_LARGE":
        return "Export a fresh handover from Atelier and use the original JSON file."
    if code == "LLM_API_ERROR":
        return "Check OpenAI access and service status before starting a new run."
    if code == "LLM_PROMPT_ERROR":
        return "Check that the repository includes the required prompt file."
    if code.startswith("LLM_"):
        return "No Notion page was submitted. Check model support for the required structured output."
    if code == "INVALID_PAYLOAD":
        return "No Notion page was submitted. Review the handover and destination settings before trying again."
    if code in ("APPROVAL_INVALID", "REVIEW_EXPIRED"):
        return "Start a fresh handover and review the current export and destination before approving delivery."
    if code == "DUPLICATE":
        if mode == "mock":
            return "This design already has a local simulated delivery record. Review the existing mock run evidence."
        return "This design was already submitted to this destination. Use the existing page."
    if code == "REVISION_REQUIRES_REVIEW":
        return "Review the existing page and the changed export before taking further action."
    if code == "DESTINATION_FAILED" and stage == "preflight":
        return "Check the Notion connection, data source, and required fields before retrying."
    if code == "DESTINATION_FAILED":
        return "Review the rejection and verify that no page exists before approving a retry."
    if code == "REGISTRY_FAILED":
        return "Keep the SQLite registry intact and check local storage before trying again."
    if code == "EVIDENCE_FAILED":
        return "Check local storage and write access to the run records."
    if code in ("CONFIG_MISSING", "CONFIG_INVALID"):
        return "Check the required settings privately using the README setup instructions."
    return None
