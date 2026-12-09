from pydantic import BaseModel

MAX_TAGS_PER_PROBLEM = 5


class TagResponse(BaseModel):
    slug: str
    name_vi: str
    name_en: str
