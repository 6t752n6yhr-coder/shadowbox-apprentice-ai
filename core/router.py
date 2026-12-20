"""Deterministic Stage-1 FTS5 + net_value_score Router (Progressive Skill Disclosure)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from memory.db import MemoryDB


@dataclass
class RoutedContext:
    skills_index: list[dict[str, Any]]
    experiences: list[dict[str, Any]]

    def format_prompt_block(self) -> str:
        lines: list[str] = ["ACTIVE SKILLS INDEX (top-k progressive disclosure; call load_skill to deploy):"]
        if not self.skills_index:
            lines.append("- (no learned skills matching this task yet)")
        else:
            for s in self.skills_index:
                hint = f" | Visual check: {s['visual_check_hint']}" if s.get("visual_check_hint") else ""
                lines.append(
                    f"- {s['skill_id']} ({s['domain']}, score={s['net_value_score']:.2f}): "
                    f"{s['trigger_summary']}{hint}"
                )

        lines.append("\nTOP ACTION-LEVEL EXPERIENCES (word-capped tactics & user taste):")
        if not self.experiences:
            lines.append("- (no relevant experiences yet)")
        else:
            for e in self.experiences:
                lines.append(f"- [{e['category']}] When {e['trigger_context']}: {e['action_rule']}")
        return "\n".join(lines)


class DualStreamRouter:
    """Narrows 300+ skills down to top-5 compact one-line summaries (~250 tokens) at O(1) RAM."""

    def __init__(self, db: MemoryDB, top_k_skills: int = 5, top_k_experiences: int = 5):
        self.db = db
        self.top_k_skills = top_k_skills
        self.top_k_experiences = top_k_experiences

    def route(self, prompt: str, domain: str = "general") -> RoutedContext:
        skills = self.db.search_skills(query=prompt, domain=domain, limit=self.top_k_skills)
        experiences = self.db.search_experiences(
            query=prompt, domain=domain, limit=self.top_k_experiences
        )
        return RoutedContext(skills_index=skills, experiences=experiences)
