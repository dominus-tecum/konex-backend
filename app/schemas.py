from pydantic import BaseModel, EmailStr, Field
from datetime import date, datetime
from typing import Optional
from enum import Enum

# Enums
class TransactionType(str, Enum):
    INCOME = "income"
    EXPENSE = "expense"

# ✅ MOVE UserRole HERE - BEFORE UserBase
class UserRole(str, Enum):
    ADMIN = "admin"
    USER = "user"

# ✅ ADD THIS - UserStatus enum
class UserStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    REJECTED = "rejected"

# User schemas
class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    role: UserRole = UserRole.USER
    status: UserStatus = UserStatus.PENDING  # ✅ ADD THIS LINE

class UserCreate(UserBase):
    password: str = Field(..., min_length=6)

class UserLogin(BaseModel):
    username: str
    password: str

class UserResponse(UserBase):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

# Transaction schemas
class TransactionBase(BaseModel):
    type: TransactionType
    category: str
    amount: float = Field(..., gt=0)
    date: date
    description: Optional[str] = None
    payment_method: Optional[str] = None

class TransactionCreate(TransactionBase):
    pass

class TransactionUpdate(BaseModel):
    type: Optional[TransactionType] = None
    category: Optional[str] = None
    amount: Optional[float] = Field(None, gt=0)
    date: Optional[str] = None
    description: Optional[str] = None
    payment_method: Optional[str] = None

class TransactionResponse(TransactionBase):
    id: int
    user_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# Summary schemas
class CategorySummary(BaseModel):
    category: str
    total: float
    count: int

class DateRangeSummary(BaseModel):
    start_date: date
    end_date: date
    total_income: float
    total_expense: float
    net_balance: float
    income_by_category: list[CategorySummary]
    expense_by_category: list[CategorySummary]

# Token schemas
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[int] = None