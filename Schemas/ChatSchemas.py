from pydantic import BaseModel, Field


class RenameChat(BaseModel):
    group_name: str = Field(
        min_length=1,
        max_length=200
    )