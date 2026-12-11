from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PracticeCriterionOutput(StrictModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=2, max_length=1000)
    guidance: str = Field(min_length=2, max_length=1500)
    max_score: int = Field(ge=1, le=20)


class PracticeItemOutput(StrictModel):
    item_type: Literal["text", "test"]
    title: str = Field(min_length=2, max_length=250)
    prompt: str = Field(min_length=3, max_length=5000)
    max_score: int = Field(ge=1, le=20)
    options: list[str] = Field(default_factory=list, max_length=8)
    correct_option_index: int | None = Field(default=None, ge=0, le=7)
    reference_answer: str = Field(min_length=1, max_length=3000)
    criteria: list[PracticeCriterionOutput] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def validate_test_configuration(self) -> "PracticeItemOutput":
        if self.item_type == "test":
            if len(self.options) < 2:
                raise ValueError("A test item requires at least two options")
            if self.correct_option_index is None or self.correct_option_index >= len(
                self.options
            ):
                raise ValueError("A test item requires a valid correct_option_index")
        elif self.options or self.correct_option_index is not None:
            raise ValueError("Text items must not contain test options")
        return self


class PracticeAssignmentOutput(StrictModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=2000)
    instructions: str = Field(min_length=3, max_length=3000)
    due_in_days: int = Field(ge=1, le=14)
    max_attempts: int = Field(default=2, ge=1, le=3)
    items: list[PracticeItemOutput] = Field(min_length=1, max_length=5)
    limitations: list[str] = Field(default_factory=list, max_length=8)
