#!/usr/bin/env python3
"""Shared task key helpers."""

from __future__ import annotations


def normalize_task_identity(task_title: str) -> str:
    normalized_title = "".join(ch.lower() if ch.isalnum() else "-" for ch in task_title.strip())
    return "-".join(filter(None, normalized_title.split("-")))


def build_task_key(
    tool: str,
    project_path: str,
    session_hint: str,
    task_title: str,
    fallback_identity: str,
) -> str:
    identity = session_hint or normalize_task_identity(task_title) or fallback_identity
    return "::".join([tool, project_path, identity])
