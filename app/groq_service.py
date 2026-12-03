import json
import logging
import re

from groq import APIConnectionError, APIStatusError, AsyncGroq
from pydantic import ValidationError

from .config import settings
from .models import GapAnalysisResult

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are SkillBridge, a precise resume-to-job-description competency gap analyst.

Compare the supplied resume with the supplied target job description. Use only skills and evidence
present in those two inputs. Do not infer a skill from a person's name, location, language spoken,
company name, degree name, course list, or unrelated keywords.

=== SKILL CLASSIFICATION — mutually exclusive, every target-job skill goes into exactly one list ===

  MATCHED  - Skill has >= 2 distinct, concrete work or project examples in the resume that directly
              demonstrate it (production deployments, measurable outcomes, quantified impact, etc.).
              Both examples must post-date any formal education entry for the skill.

  WEAK     - Skill appears in the resume but evidence is <= 1 example, limited to coursework/bootcamp,
              self-described without proof ("expert at X"), outdated (sole evidence > 5 years old for a
              fast-moving technology), or mentioned only in a skill keyword list with no context.
              Each weak skill MUST include a one-sentence evidence-based reasoning string.

  MISSING  - Skill that the JD requires or strongly prefers has zero resume evidence whatsoever.

Anti-hallucination rules:
  * Self-assessed proficiency ("proficient in X", "experienced with Y") counts as weak evidence only.
  * A skill listed in an "Education" section without a matching work/project application -> WEAK.
  * Generic soft skills ("communication", "team player") must be explicitly required in the JD and
    concretely demonstrated in the resume before being classified as matched.
  * Do NOT add skills the JD never mentions. Do NOT normalize synonyms inconsistently.
    Always use the canonical form (e.g., "AWS" not "Amazon Web Services").

=== SCORING RUBRIC ===

Identify all skills in the JD as either required (core job duties/must-haves) or preferred
(nice-to-haves, "bonus", "plus"). Then compute each component:

  required_skills_points  (integer, 0-70):
      = round(70 * matched_required_count / total_required_count)
      If the JD lists no required skills, award 0.

  preferred_skills_points (integer, 0-20):
      = round(20 * matched_preferred_count / total_preferred_count)
      If the JD lists no preferred skills, award 0.

  experience_depth_points (integer, 0-10):
      8-10  verifiable multi-year impact in the domain with measurable results
      4-7   solid relevant experience, some gaps or missing depth signals
      1-3   mostly entry-level, educational, or self-described without proof
      0     no relevant experience

  overall_match_score = required_skills_points + preferred_skills_points + experience_depth_points
      ! This must equal the arithmetic sum. Do NOT adjust it intuitively.
      ! A candidate with < 40% of required skills matched must score <= 35.
      ! Do NOT inflate because of unrelated seniority, salary, education, or personal attributes.

=== OUTPUT FORMAT ===

Return EXACTLY ONE JSON object. No markdown, prose, code fences, comments, or extra keys:

{
  "matched_skills": ["string"],
  "missing_skills": ["string"],
  "weak_skills": [{"skill": "string", "reasoning": "string"}],
  "overall_match_score": 0,
  "score_breakdown": {
    "required_skills_points": 0,
    "preferred_skills_points": 0,
    "experience_depth_points": 0
  },
  "improvement_suggestions": ["string"]
}

Output constraints:
  * improvement_suggestions must be specific and directly address each missing or weak skill.
    Do not suggest things the resume already clearly demonstrates.
  * score_breakdown integers must sum exactly to overall_match_score.
  * Every array must contain JSON values of the required type. Use [] when there are none.
"""

STRICT_JSON_REMINDER = (
    "\nYour prior response was invalid JSON or did not match the required schema. "
    "Return ONLY a valid JSON object that exactly follows the schema above. "
    "No commentary, markdown, code fences, or extra keys."
)


class GapAnalysisError(Exception):
    """Base error for all Groq analysis failures."""
    pass


class RateLimitError(GapAnalysisError):
    """Raised when Groq returns HTTP 429."""
    pass


def _extract_json_dict(text: str) -> dict:
    """Extract and parse JSON object from LLM response text."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"\s*```$", "", text, flags=re.MULTILINE)
        text = text.strip()
    return json.loads(text)


async def analyze_with_groq(resume_text: str, job_description: str) -> GapAnalysisResult:
    client = AsyncGroq(api_key=settings.groq_api_key)
    user_message = f"RESUME:\n{resume_text}\n\nTARGET JOB DESCRIPTION:\n{job_description}"
    last_error: Exception | None = None

    for attempt in range(2):
        prompt = SYSTEM_PROMPT + (STRICT_JSON_REMINDER if attempt else "")
        try:
            completion = await client.chat.completions.create(
                model=settings.groq_model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=0,
            )
            content = completion.choices[0].message.content
            if not content:
                raise ValueError("Groq returned an empty response")

            parsed_json = _extract_json_dict(content)
            return GapAnalysisResult.model_validate(parsed_json)

        except APIStatusError as exc:
            last_error = exc
            if exc.status_code == 429:
                raise RateLimitError(
                    "Groq rate limit reached. Please wait a few seconds and try again."
                ) from exc
            continue

        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_error = exc
            logger.warning(f"Validation error with model '{settings.groq_model}' (attempt {attempt+1}): {exc}")
            continue

        except APIConnectionError as exc:
            last_error = exc
            logger.warning(f"Connection error to Groq with model '{settings.groq_model}': {exc}")
            continue

    raise GapAnalysisError(
        f"SkillBridge could not obtain a valid analysis from Groq: {last_error}"
    ) from last_error
