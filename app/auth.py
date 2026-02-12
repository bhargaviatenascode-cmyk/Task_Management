from passlib.context import CryptContext
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from jose import JWTError, jwt
from fastapi import HTTPException, status
from uuid import UUID

from .config import settings
from .schemas import TokenData


# Password hashing
pwd_context = CryptContext(
    schemes=["bcrypt_sha256"],
    deprecated="auto"
)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """
    bcrypt (and bcrypt_sha256) supports max 72 bytes only.
    So we MUST truncate before hashing.
    """
    safe_password = password[:72]   # ✅ FIX IS HERE
    return pwd_context.hash(safe_password)


# JWT functions
def create_access_token(
    data: Dict[str, Any],
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create a JWT access token
    NOTE: `data` MUST contain 'sub' as a string (user_id)
    """
    to_encode = data.copy()

    expire = datetime.utcnow() + (
        expires_delta
        if expires_delta
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    to_encode.update({
        "exp": expire,
        "iat": datetime.utcnow()
    })

    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM
    )
    return encoded_jwt


def verify_token(token: str) -> TokenData:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )

        sub = payload.get("sub")
        email = payload.get("email")

        if sub is None:
            raise credentials_exception

        return TokenData(
            user_id=UUID(sub),
            email=email
        )

    except (JWTError, ValueError):
        raise credentials_exception