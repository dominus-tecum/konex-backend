from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import and_
from datetime import date, datetime, timedelta
from typing import Optional
from .database import get_db
from .models import User, Transaction
from .schemas import (
    UserCreate, UserResponse, Token,
    TransactionCreate, TransactionUpdate, TransactionResponse,
    TransactionType, DateRangeSummary, CategorySummary
)
from .auth import (
    get_password_hash, authenticate_user, create_access_token,
    get_current_active_user
)
from .config import settings

# Create main router
router = APIRouter()

# ============ AUTHENTICATION ENDPOINTS ============

@router.post("/auth/register", response_model=UserResponse, tags=["Authentication"])
def register_user(user_data: UserCreate, db: Session = Depends(get_db)):
    """Register a new user"""
    # Check if username exists
    existing_user = db.query(User).filter(User.username == user_data.username).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )
    
    # Check if email exists
    existing_email = db.query(User).filter(User.email == user_data.email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Create new user
    hashed_password = get_password_hash(user_data.password)
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        password_hash=hashed_password
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return new_user

@router.post("/auth/login", response_model=Token, tags=["Authentication"])
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """Login and get access token"""
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.id},
        expires_delta=access_token_expires
    )
    
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/auth/me", response_model=UserResponse, tags=["Authentication"])
def get_current_user(current_user: User = Depends(get_current_active_user)):
    """Get current user information"""
    return current_user


# ============ TRANSACTION ENDPOINTS ============

@router.post("/transactions/", response_model=TransactionResponse, tags=["Transactions"])
def create_transaction(
    transaction_data: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Create a new transaction (income or expense)"""
    # Validate category based on type
    if transaction_data.type == TransactionType.INCOME:
        valid_categories = [
            "Rent", "Bank Withdrawal", "Electric Fee", 
            "Water Consumption Fee", "Room Rent", "Studio Rent", "Miscellaneous"
        ]
    else:
        valid_categories = [
            "Electric Fee", "Water Consumption Fee", "VAT", "Salary",
            "Salary Tax", "Pension", "Photocopy", "Taxi", "Wifi",
            "Security Expense", "Miscellaneous"
        ]
    
    if transaction_data.category not in valid_categories:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid category for {transaction_data.type.value}"
        )
    
    # ✅ FIX: Convert date string to date object for SQLite if needed
    from datetime import datetime
    if isinstance(transaction_data.date, str):
        try:
            transaction_date = datetime.strptime(transaction_data.date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid date format. Use YYYY-MM-DD"
            )
    else:
        transaction_date = transaction_data.date
    
    # Create transaction
    new_transaction = Transaction(
        user_id=current_user.id,
        type=transaction_data.type,
        category=transaction_data.category,
        amount=transaction_data.amount,
        date=transaction_date,
        description=transaction_data.description,
        payment_method=transaction_data.payment_method
    )
    
    db.add(new_transaction)
    db.commit()
    db.refresh(new_transaction)
    
    return new_transaction


@router.get("/transactions/", response_model=list[TransactionResponse], tags=["Transactions"])
def get_transactions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    type: Optional[TransactionType] = None,
    category: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    """Get all transactions for the current user with filters"""
    query = db.query(Transaction).filter(Transaction.user_id == current_user.id)
    
    # Apply filters
    if type:
        query = query.filter(Transaction.type == type)
    if category:
        query = query.filter(Transaction.category == category)
    if start_date:
        query = query.filter(Transaction.date >= start_date)
    if end_date:
        query = query.filter(Transaction.date <= end_date)
    
    # Order by date (newest first)
    query = query.order_by(Transaction.date.desc(), Transaction.created_at.desc())
    
    # Pagination
    transactions = query.offset(offset).limit(limit).all()
    
    return transactions

@router.get("/transactions/{transaction_id}", response_model=TransactionResponse, tags=["Transactions"])
def get_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get a specific transaction by ID"""
    transaction = db.query(Transaction).filter(
        and_(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id
        )
    ).first()
    
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    return transaction

@router.put("/transactions/{transaction_id}", response_model=TransactionResponse, tags=["Transactions"])
def update_transaction(
    transaction_id: int,
    transaction_data: TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Update a transaction"""
    transaction = db.query(Transaction).filter(
        and_(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id
        )
    ).first()
    
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    # Update fields
    update_data = transaction_data.model_dump(exclude_unset=True)
    
    # ✅ FIX: Convert date string to date object for SQLite
    if "date" in update_data and update_data["date"] is not None:
        from datetime import datetime
        try:
            update_data["date"] = datetime.strptime(update_data["date"], "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid date format. Use YYYY-MM-DD"
            )
    
    for field, value in update_data.items():
        setattr(transaction, field, value)
    
    db.commit()
    db.refresh(transaction)
    
    return transaction



@router.delete("/transactions/{transaction_id}", tags=["Transactions"])
def delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Delete a transaction"""
    transaction = db.query(Transaction).filter(
        and_(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id
        )
    ).first()
    
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    db.delete(transaction)
    db.commit()
    
    return {"message": "Transaction deleted successfully"}

@router.get("/transactions/summary/date-range", response_model=DateRangeSummary, tags=["Transactions"])
def get_summary_by_date_range(
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get income/expense summary for a date range"""
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date must be before end date"
        )
    
    # Get all transactions in date range
    transactions = db.query(Transaction).filter(
        and_(
            Transaction.user_id == current_user.id,
            Transaction.date >= start_date,
            Transaction.date <= end_date
        )
    ).all()
    
    # Calculate totals
    total_income = sum(t.amount for t in transactions if t.type == TransactionType.INCOME)
    total_expense = sum(t.amount for t in transactions if t.type == TransactionType.EXPENSE)
    net_balance = total_income - total_expense
    
    # Group by category for income
    income_by_category = {}
    for t in transactions:
        if t.type == TransactionType.INCOME:
            if t.category not in income_by_category:
                income_by_category[t.category] = {"total": 0, "count": 0}
            income_by_category[t.category]["total"] += t.amount
            income_by_category[t.category]["count"] += 1
    
    # Group by category for expense
    expense_by_category = {}
    for t in transactions:
        if t.type == TransactionType.EXPENSE:
            if t.category not in expense_by_category:
                expense_by_category[t.category] = {"total": 0, "count": 0}
            expense_by_category[t.category]["total"] += t.amount
            expense_by_category[t.category]["count"] += 1
    
    # Convert to CategorySummary objects
    income_summary = [
        CategorySummary(category=cat, total=data["total"], count=data["count"])
        for cat, data in income_by_category.items()
    ]
    expense_summary = [
        CategorySummary(category=cat, total=data["total"], count=data["count"])
        for cat, data in expense_by_category.items()
    ]
    
    return DateRangeSummary(
        start_date=start_date,
        end_date=end_date,
        total_income=total_income,
        total_expense=total_expense,
        net_balance=net_balance,
        income_by_category=income_summary,
        expense_by_category=expense_summary
    )


# ============ REPORT ENDPOINTS ============

@router.get("/reports/monthly/{year}/{month}", tags=["Reports"])
def get_monthly_report(
    year: int,
    month: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get monthly report for a specific month"""
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="Invalid month")
    
    # Calculate date range
    start_date = date(year, month, 1)
    if month == 12:
        end_date = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        end_date = date(year, month + 1, 1) - timedelta(days=1)
    
    # Get transactions for the month
    transactions = db.query(Transaction).filter(
        and_(
            Transaction.user_id == current_user.id,
            Transaction.date >= start_date,
            Transaction.date <= end_date
        )
    ).all()
    
    # Calculate daily totals
    daily_income = {}
    daily_expense = {}
    category_totals = {}
    
    for t in transactions:
        date_key = t.date.isoformat()
        
        if t.type == TransactionType.INCOME:
            daily_income[date_key] = daily_income.get(date_key, 0) + t.amount
        else:
            daily_expense[date_key] = daily_expense.get(date_key, 0) + t.amount
        
        # Category totals
        if t.category not in category_totals:
            category_totals[t.category] = {"income": 0, "expense": 0}
        if t.type == TransactionType.INCOME:
            category_totals[t.category]["income"] += t.amount
        else:
            category_totals[t.category]["expense"] += t.amount
    
    total_income = sum(daily_income.values())
    total_expense = sum(daily_expense.values())
    net_balance = total_income - total_expense
    
    return {
        "year": year,
        "month": month,
        "start_date": start_date,
        "end_date": end_date,
        "total_income": total_income,
        "total_expense": total_expense,
        "net_balance": net_balance,
        "daily_income": daily_income,
        "daily_expense": daily_expense,
        "category_totals": category_totals,
        "transaction_count": len(transactions)
    }

@router.get("/reports/category-breakdown", tags=["Reports"])
def get_category_breakdown(
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get category breakdown for a date range"""
    if start_date > end_date:
        raise HTTPException(status_code=400, detail="Start date must be before end date")
    
    # Get all transactions
    transactions = db.query(Transaction).filter(
        and_(
            Transaction.user_id == current_user.id,
            Transaction.date >= start_date,
            Transaction.date <= end_date
        )
    ).all()
    
    # Group by category and type
    breakdown = {}
    for t in transactions:
        key = f"{t.type.value}_{t.category}"
        if key not in breakdown:
            breakdown[key] = {
                "type": t.type.value,
                "category": t.category,
                "total": 0,
                "count": 0
            }
        breakdown[key]["total"] += t.amount
        breakdown[key]["count"] += 1
    
    return {
        "start_date": start_date,
        "end_date": end_date,
        "breakdown": list(breakdown.values())
    }

@router.get("/reports/year-to-date", tags=["Reports"])
def get_year_to_date(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get year-to-date summary"""
    today = date.today()
    start_date = date(today.year, 1, 1)
    
    transactions = db.query(Transaction).filter(
        and_(
            Transaction.user_id == current_user.id,
            Transaction.date >= start_date,
            Transaction.date <= today
        )
    ).all()
    
    total_income = sum(t.amount for t in transactions if t.type == TransactionType.INCOME)
    total_expense = sum(t.amount for t in transactions if t.type == TransactionType.EXPENSE)
    
    return {
        "year": today.year,
        "start_date": start_date,
        "end_date": today,
        "total_income": total_income,
        "total_expense": total_expense,
        "net_balance": total_income - total_expense,
        "total_transactions": len(transactions)
    }

# ============ ADMIN ENDPOINTS ============

@router.get("/admin/users", tags=["Admin"])
def get_all_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get all users - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return db.query(User).all()

@router.get("/admin/transactions", tags=["Admin"])
def get_all_transactions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get all transactions - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return db.query(Transaction).all()

@router.put("/admin/transactions/{transaction_id}", tags=["Admin"])
def admin_update_transaction(
    transaction_id: int,
    transaction_data: TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Update any transaction - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    transaction = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    
    update_data = transaction_data.model_dump(exclude_unset=True)
    
    # ✅ FIX: Convert date string to date object for SQLite
    if "date" in update_data and update_data["date"] is not None:
        from datetime import datetime
        try:
            update_data["date"] = datetime.strptime(update_data["date"], "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid date format. Use YYYY-MM-DD"
            )
    
    for field, value in update_data.items():
        setattr(transaction, field, value)
    
    db.commit()
    db.refresh(transaction)
    return transaction

@router.delete("/admin/transactions/{transaction_id}", tags=["Admin"])
def admin_delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Delete any transaction - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    transaction = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    
    db.delete(transaction)
    db.commit()
    return {"message": "Transaction deleted"}

@router.delete("/admin/transactions/delete-all", tags=["Admin"])
def admin_delete_all_transactions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Delete all transactions - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    db.query(Transaction).delete()
    db.commit()
    return {"message": "All transactions deleted"}    

# app/routers.py - Add these endpoints

# ============ ADMIN USER MANAGEMENT ============

@router.get("/admin/users/pending", tags=["Admin"])
def get_pending_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get all pending users - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    users = db.query(User).filter(User.status == "pending").all()
    return users

@router.put("/admin/users/{user_id}/approve", tags=["Admin"])
def approve_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Approve a user - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.status = "active"
    db.commit()
    db.refresh(user)
    
    return {"message": f"User {user.username} approved successfully"}

@router.put("/admin/users/{user_id}/reject", tags=["Admin"])
def reject_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Reject a user - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.status = "rejected"
    db.commit()
    db.refresh(user)
    
    return {"message": f"User {user.username} rejected"}

@router.get("/admin/users", tags=["Admin"])
def get_all_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get all users with their status - Admin only"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    users = db.query(User).all()
    return users
