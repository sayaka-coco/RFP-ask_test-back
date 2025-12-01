from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from datetime import timedelta
import uuid
import os
from dotenv import load_dotenv
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

from database import get_db, engine, Base
from models import User, UserGoogleAccount, AuditLog
from schemas import (
    LoginRequest, LoginResponse, UserResponse,
    GoogleLoginRequest, Token
)
from auth import (
    verify_password, create_access_token, get_current_user,
    ACCESS_TOKEN_EXPIRE_MINUTES, get_password_hash
)

load_dotenv()

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="ask Login API", version="1.0.0")

# CORS configuration
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")


def create_audit_log(db: Session, user_id: str, action: str, ip_address: str = None):
    """Helper function to create audit log entries."""
    audit_log = AuditLog(
        user_id=user_id,
        action=action,
        ip_address=ip_address
    )
    db.add(audit_log)
    db.commit()


@app.get("/")
def read_root():
    """Root endpoint."""
    return {
        "message": "ask Login API",
        "version": "1.0.0",
        "endpoints": {
            "login": "/auth/login",
            "google_login": "/auth/google",
            "logout": "/auth/logout",
            "me": "/auth/me"
        }
    }


@app.post("/auth/login", response_model=LoginResponse)
def login(
    login_data: LoginRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Email + Password login endpoint.

    - Verifies user credentials
    - Creates JWT access token
    - Logs the login action
    """
    # Find user by email
    user = db.query(User).filter(User.email == login_data.email).first()

    if not user:
        # Log failed login attempt (without user_id since user not found)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    # Verify password
    if not user.hashed_password or not verify_password(login_data.password, user.hashed_password):
        # Log failed login
        create_audit_log(db, user.id, "login_failed", request.client.host if request.client else None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    # Check if user is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User account is inactive"
        )

    # Create access token
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.id, "email": user.email, "role": user.role},
        expires_delta=access_token_expires
    )

    # Log successful login
    create_audit_log(db, user.id, "login", request.client.host if request.client else None)

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse(
            id=user.id,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at
        )
    )


@app.post("/auth/google", response_model=LoginResponse)
def google_login(
    google_data: GoogleLoginRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Google OAuth login endpoint.

    - Verifies Google ID token
    - Creates or retrieves user account
    - Links Google account if not already linked
    - Creates JWT access token
    """
    try:
        # Verify the Google ID token
        idinfo = id_token.verify_oauth2_token(
            google_data.credential,
            google_requests.Request(),
            GOOGLE_CLIENT_ID
        )

        # Extract Google user info
        google_sub = idinfo['sub']
        google_name = idinfo.get('name')  # ← Googleアカウントの表示名11/30追加
        google_email = idinfo['email']
        profile_picture = idinfo.get('picture', None)

        # Check if Google account already exists
        google_account = db.query(UserGoogleAccount).filter(
            UserGoogleAccount.google_sub == google_sub
        ).first()

        if google_account:
            # User already exists with this Google account
            user = google_account.user
        else:
            # Check if user exists with this email (for linking)
            user = db.query(User).filter(User.email == google_email).first()

            if user:
                # Link existing user with Google account
                new_google_account = UserGoogleAccount(
                    user_id=user.id,
                    google_sub=google_sub,
                    google_email=google_email,
                    google_name=google_name,
                    profile_picture_url=profile_picture
                )
                db.add(new_google_account)
                # If the User has no full_name, populate it from Google name
                if google_name and not getattr(user, "full_name", None):
                    user.full_name = google_name
                    db.add(user)

                db.commit()
                # Refresh user so relationship fields are populated
                db.refresh(user)
            else:
                # Create new user with Google account
                user_id = str(uuid.uuid4())
                new_user = User(
                    id=user_id,
                    email=google_email,
                    full_name=google_name,  #11/30追加
                    hashed_password=None,  # No password for Google-only users
                    role=0,  # Default to Student role
                    is_active=True
                )
                db.add(new_user)
                db.flush()

                new_google_account = UserGoogleAccount(
                    user_id=user_id,
                    google_name=google_name,#11/30追加
                    google_sub=google_sub,
                    google_email=google_email,
                    profile_picture_url=profile_picture
                )
                db.add(new_google_account)
                db.commit()
                db.refresh(new_user)
                user = new_user

        # Check if user is active
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User account is inactive"
            )

        # Create access token
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={"sub": user.id, "email": user.email, "role": user.role},
            expires_delta=access_token_expires
        )

        # Log successful login
        create_audit_log(db, user.id, "google_login", request.client.host if request.client else None)

        # Determine display name: prefer User.full_name, then linked Google account name
        display_name = None
        if getattr(user, "full_name", None):
            display_name = user.full_name
        elif getattr(user, "google_account", None) and getattr(user.google_account, "google_name", None):
            display_name = user.google_account.google_name

        return LoginResponse(
            access_token=access_token,
            token_type="bearer",
            user=UserResponse(
                id=user.id,
                full_name=display_name,
                email=user.email,
                role=user.role,
                is_active=user.is_active,
                created_at=user.created_at
            )
        )

    except ValueError as e:
        # Invalid token
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Google token: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing Google login: {str(e)}"
        )


@app.post("/auth/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Logout endpoint.

    - Logs the logout action
    - In JWT implementation, actual token invalidation happens client-side
    """
    # Log logout
    create_audit_log(db, current_user.id, "logout", request.client.host if request.client else None)

    return {"message": "Successfully logged out"}


@app.get("/auth/me", response_model=UserResponse)
def get_current_user_info(current_user: User = Depends(get_current_user)):
    """
    Get current authenticated user information.

    - Returns user details based on JWT token
    """
    return UserResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        role=current_user.role,
        is_active=current_user.is_active,
        created_at=current_user.created_at
    )


@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}
