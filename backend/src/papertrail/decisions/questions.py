TASK_TYPE_QUESTION = {
    "type": "choice",
    "instructions": "Identify the primary task the user wants to perform based on the requested outcome.",
    "criteria": {
        "general_qa": "General explanations, educational questions and everyday knowledge without a specific source.",
        "literature_research": "Academic papers, research literature, authors, methodologies and research gaps.",
        "document_qa": "Questions requiring user-uploaded or workspace documents.",
        "data_analysis": "Numerical analysis, spreadsheets, datasets, calculations and charts.",
        "coding": "Programming, debugging, software design and code explanations.",
        "other": "Tasks that do not fit the available categories or need clarification.",
    },
}

QUESTIONS = {
    "task_type": TASK_TYPE_QUESTION,
    "needs_current_web": {
        "type": "noul",
        "instructions": "Does accurately answering require retrieving current or external information from the web?",
    },
    "needs_workspace_sources": {
        "type": "noul",
        "instructions": "Does this question require retrieving user-uploaded or workspace-specific information?",
    },
    "needs_calculation": {
        "type": "noul",
        "instructions": "Does this task require numerical computation, data transformation or structured dataset processing?",
    },
    "complexity": {
        "type": "score",
        "instructions": "Estimate task complexity from the number of reasoning stages, sources and operations.",
        "criteria": [
            "Simple: One straightforward operation or answer.",
            "Moderate: Several reasoning steps or a few sources.",
            "Complex: Multi-stage research, synthesis or analysis.",
        ],
    },
}
