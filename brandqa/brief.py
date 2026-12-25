"""Validate and preserve the campaign context supplied with a report."""
import json
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class CampaignBrief(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    objective: str = Field(default='', max_length=1000)
    audience: str = Field(default='', max_length=1000)
    audience_needs: str = Field(default='', max_length=1000)
    audience_interests: str = Field(default='', max_length=1000)
    audience_source: str = Field(default='', max_length=1000)
    channel: str = Field(default='', max_length=1000)
    market: str = Field(default='', max_length=120)
    category: str = Field(default='', max_length=120)
    key_message: str = Field(default='', max_length=1000)
    desired_action: str = Field(default='', max_length=1000)


def parse_brief(raw):
    try:
        if len(raw) > 12000:
            raise ValueError('Campaign brief is too long.')
        return CampaignBrief.model_validate(json.loads(raw)).model_dump()
    except (ValueError, ValidationError, TypeError) as exc:
        raise ValueError('Campaign brief must contain only valid text fields of at most 1000 characters each.') from exc


def model_context(context, brief):
    """Keep the original free-form context while labeling supplied facts and gaps."""
    if not any(brief.values()):
        return context
    return json.dumps({'additional_context': context, 'campaign_brief': brief}, ensure_ascii=False)
