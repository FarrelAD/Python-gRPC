"""Shared Pydantic Annotated domain constraint types for PZEM-004T telemetry."""

from typing import Annotated

from pydantic import Field, StringConstraints

DeviceId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Voltage = Annotated[float, Field(ge=0.0, le=1000.0)]
Current = Annotated[float, Field(ge=0.0, le=1000.0)]
NonNegativeFloat = Annotated[float, Field(ge=0.0)]
Frequency = Annotated[float, Field(ge=45.0, le=65.0)]
PowerFactor = Annotated[float, Field(ge=0.0, le=1.0)]
