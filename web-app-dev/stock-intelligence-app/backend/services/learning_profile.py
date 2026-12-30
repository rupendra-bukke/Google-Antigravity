"""
Career profile and learning roadmap used by the weekly Data & AI Pulse report.

Edit this file to change what the report checks against: skills, the work
project's architecture, career direction and the roadmap list.

This repo is public. Keep this file to career skills only: no names, emails,
employer names, internal project names, tokens or personal amounts.
The work project's name is optional and comes from the LEARNING_PROJECT_NAME
environment setting on Render (default: "my work project").
"""

from __future__ import annotations

import os

ROLE_SUMMARY = "BI Developer / Data Analyst working in the automotive domain."

CURRENT_SKILLS: dict[str, list[str]] = {
    "Business Intelligence": [
        "Power BI",
        "DAX",
        "Power Query",
        "Data modelling",
        "Dashboard development",
        "Report performance optimization",
    ],
    "Data Engineering": [
        "Databricks",
        "PySpark",
        "Spark SQL",
        "Delta Lake",
        "Medallion architecture (Bronze, Silver, Gold)",
        "Unity Catalog",
        "Data transformation and validation",
    ],
    "Cloud and Data Platforms": [
        "Microsoft Azure",
        "Azure Data Lake Storage Gen2",
        "Azure Synapse Analytics",
        "SharePoint integrations",
        "Azure Functions",
    ],
    "Real-time Analytics": [
        "Grafana",
        "Azure Data Explorer",
        "KQL",
    ],
    "Development": [
        "SQL (good understanding)",
        "Python (basic, planning to improve)",
        "VS Code",
        "Git and GitHub",
        "Data pipeline development and automation",
    ],
}

PROJECT_ARCHITECTURE = (
    "SAP / SharePoint -> Azure Functions -> ADLS Gen2 -> Databricks -> "
    "Bronze -> Silver -> Gold -> Power BI"
)

PROJECT_RESPONSIBILITIES = (
    "Data transformations, Databricks notebook development, data validation, "
    "business logic, Power BI report development, DAX, dashboard optimization "
    "and understanding end-to-end data flows."
)

CAREER_DIRECTION = (
    "BI Developer -> Analytics Engineer -> AI-enabled Analytics Engineer. "
    "Keep the existing BI and data engineering foundation and add AI on top of it; "
    "do not abandon it without strong evidence."
)

# The roadmap the report must give a verdict on, in this order.
ROADMAP: list[str] = [
    "Advanced SQL",
    "Python intermediate",
    "Advanced PySpark",
    "Databricks and Unity Catalog",
    "Delta Lake and performance optimization",
    "Azure AI and LLM fundamentals",
    "LLM APIs and prompt engineering",
    "AI agents and tool calling",
    "RAG and vector search",
    "AI-powered analytics",
    "AI governance and evaluation",
]

RESEARCH_AREAS: list[str] = [
    "New AI models and major model improvements",
    "Agentic AI and autonomous AI agents",
    "AI-assisted software and data engineering",
    "Databricks AI developments and new capabilities",
    "Microsoft Fabric, Azure AI and Microsoft ecosystem",
    "Power BI, Copilot and conversational BI",
    "AI integration with enterprise data platforms",
    "RAG, vector databases and semantic search",
    "Python, SQL and AI-assisted coding",
    "AI automation and multi-agent systems",
    "AI governance, security and evaluation",
    "Emerging technologies that could change data and analytics",
]

STACK_AREAS: list[str] = [
    "Power BI / DAX",
    "Databricks / PySpark / Delta",
    "Azure / Synapse / ADLS",
    "Grafana / ADX / KQL",
    "SQL / Python",
]


def project_name() -> str:
    name = (os.getenv("LEARNING_PROJECT_NAME") or "").strip()
    return name[:40] if name else "my work project"


def profile_block() -> str:
    skills = "\n".join(
        f"- {group}: {', '.join(items)}" for group, items in CURRENT_SKILLS.items()
    )
    return (
        f"ROLE: {ROLE_SUMMARY}\n\n"
        f"CURRENT SKILLS:\n{skills}\n\n"
        f"CURRENT PROJECT ({project_name()}):\n"
        f"- Architecture: {PROJECT_ARCHITECTURE}\n"
        f"- Responsibilities: {PROJECT_RESPONSIBILITIES}\n\n"
        f"CAREER DIRECTION: {CAREER_DIRECTION}"
    )
