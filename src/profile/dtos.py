from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

TEACHER_GENDERS = {"male", "female"}


class TeacherProfileCreateSchema(BaseModel):
    """Validation schema for creating a teacher profile."""

    bio: Optional[str] = Field(default=None, max_length=1000)
    qualification: Optional[str] = Field(default=None, max_length=150)
    skills: Optional[list[str]] = Field(default=None)
    experience_years: int = Field(default=0, ge=0)
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    teaching_mode: str = Field(default="both")
    phone: Optional[str] = Field(default=None, max_length=20)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    google_map_link: Optional[str] = Field(default=None, max_length=500)
    gender: Optional[str] = Field(default=None, description="male or female; picks the avatar")

    @field_validator("gender")
    @classmethod
    def _validate_gender(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip().lower()
        if v not in TEACHER_GENDERS:
            raise ValueError(f"gender must be one of {sorted(TEACHER_GENDERS)}")
        return v

    @field_validator("teaching_mode")
    @classmethod
    def _validate_teaching_mode(cls, v: str) -> str:
        allowed = {"online", "offline", "both"}
        if v not in allowed:
            raise ValueError(f"teaching_mode must be one of {allowed}")
        return v

    @field_validator("google_map_link")
    @classmethod
    def _validate_google_map_link(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            return None
        if not stripped.startswith(("http://", "https://")):
            raise ValueError("google_map_link must be a valid http or https URL")
        return stripped

    @model_validator(mode="after")
    def _latitude_longitude_pair(self) -> "TeacherProfileCreateSchema":
        if (self.latitude is None) ^ (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class TeacherProfileUpdateSchema(BaseModel):
    """Validation schema for updating a teacher profile."""

    bio: Optional[str] = Field(default=None, max_length=1000)
    qualification: Optional[str] = Field(default=None, max_length=150)
    skills: Optional[list[str]] = Field(default=None)
    experience_years: Optional[int] = Field(default=None, ge=0)
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    teaching_mode: Optional[str] = Field(default=None)
    phone: Optional[str] = Field(default=None, max_length=20)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    google_map_link: Optional[str] = Field(default=None, max_length=500)
    gender: Optional[str] = Field(default=None, description="male or female; picks the avatar")

    @field_validator("gender")
    @classmethod
    def _validate_gender(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip().lower()
        if v not in TEACHER_GENDERS:
            raise ValueError(f"gender must be one of {sorted(TEACHER_GENDERS)}")
        return v

    @field_validator("teaching_mode")
    @classmethod
    def _validate_teaching_mode(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        allowed = {"online", "offline", "both"}
        if v not in allowed:
            raise ValueError(f"teaching_mode must be one of {allowed}")
        return v

    @field_validator("google_map_link")
    @classmethod
    def _validate_google_map_link(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            return None
        if not stripped.startswith(("http://", "https://")):
            raise ValueError("google_map_link must be a valid http or https URL")
        return stripped

    @model_validator(mode="after")
    def _latitude_longitude_pair(self) -> "TeacherProfileUpdateSchema":
        if (self.latitude is None) ^ (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class TeacherProfileReadSchema(BaseModel):
    """Output serialization schema for teacher profile."""

    id: int
    user_id: int
    phone: Optional[str] = None
    bio: Optional[str] = None
    qualification: Optional[str] = None
    skills: Optional[list[str]] = None
    experience_years: int
    city: Optional[str] = None
    state: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    google_map_link: Optional[str] = None
    teaching_mode: str
    gender: Optional[str] = None
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TeacherPublicProfileSchema(BaseModel):
    """Public-facing teacher profile. Excludes private data."""

    id: int
    user_id: int
    name: str
    bio: Optional[str] = None
    qualification: Optional[str] = None
    skills: Optional[list[str]] = None
    experience_years: int
    city: Optional[str] = None
    state: Optional[str] = None
    teaching_mode: str
    gender: Optional[str] = None
    is_verified: bool

    model_config = {"from_attributes": True}


class StudentProfileUpdateSchema(BaseModel):
    """Validation schema for updating student profile."""

    phone: Optional[str] = Field(default=None, max_length=20)
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    learning_mode: Optional[str] = Field(default=None)
    learning_level: Optional[str] = Field(default=None)
    learning_goals: Optional[str] = Field(default=None, max_length=1000)
    skills_to_learn: Optional[list[str]] = Field(default=None)

    @field_validator("learning_mode")
    @classmethod
    def _validate_learning_mode(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        allowed = {"online", "offline", "both"}
        if v not in allowed:
            raise ValueError(f"learning_mode must be one of {allowed}")
        return v

    @field_validator("learning_level")
    @classmethod
    def _validate_learning_level(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        allowed = {"beginner", "intermediate", "advanced"}
        if v not in allowed:
            raise ValueError(f"learning_level must be one of {allowed}")
        return v


class StudentProfileReadSchema(BaseModel):
    """Output serialization schema for student profile."""

    id: int
    user_id: int
    phone: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    learning_mode: str
    learning_level: str
    learning_goals: Optional[str] = None
    skills_to_learn: Optional[list[str]] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
