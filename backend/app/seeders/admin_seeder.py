import logging
import os

from passlib.context import CryptContext
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.tenancy import unscoped
from app.core.addons import HANDWRITING_VERIFICATION
from app.models.institution import Institution, PlatformSetting
from app.models.user import User
from app.utils.constant.globals import UserRole

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
logger = logging.getLogger(__name__)

DEV_PLATFORM_EMAIL = "platform@unilms.local"
DEV_PLATFORM_PASSWORD = "platform"


def _is_production() -> bool:
    return os.getenv("ENVIRONMENT", "development").lower() == "production"


class AdminSeeder:
    """Bootstraps accounts.

    * Platform admin: from ``PLATFORM_ADMIN_EMAIL`` / ``PLATFORM_ADMIN_PASSWORD`` (idempotent).
      In development with no env set a well-known dev account is created with a loud warning.
      In production with no env set nothing is created (a warning is logged).
    * Dev convenience: ``admin@admin.com`` / ``admin`` as Admin of the default institution,
      development only. Production has no default accounts.
    """

    @staticmethod
    def seed(db: Session) -> None:
        with unscoped(db):
            AdminSeeder._seed_platform_admin(db)
            if not _is_production():
                AdminSeeder._seed_dev_admin(db)

    @staticmethod
    def _seed_platform_admin(db: Session) -> None:
        email = (os.getenv("PLATFORM_ADMIN_EMAIL") or "").strip().lower()
        password = os.getenv("PLATFORM_ADMIN_PASSWORD") or ""
        if not email or not password:
            if _is_production():
                if not db.query(User.id).filter(User.is_platform_admin.is_(True)).first():
                    logger.warning(
                        "No platform admin exists and PLATFORM_ADMIN_EMAIL / PLATFORM_ADMIN_PASSWORD are not set; "
                        "the platform console is unreachable until they are provided."
                    )
                return
            email, password = DEV_PLATFORM_EMAIL, DEV_PLATFORM_PASSWORD
            logger.warning(
                "DEV ONLY: using the built-in platform admin %s / %s. Set PLATFORM_ADMIN_EMAIL and "
                "PLATFORM_ADMIN_PASSWORD before deploying.", email, password,
            )
        existing = db.query(User).filter(func.lower(User.email) == email).first()
        if existing:
            if not existing.is_platform_admin:
                logger.error("PLATFORM_ADMIN_EMAIL %s belongs to a regular account; refusing to promote it.", email)
            return
        db.add(
            User(
                institution_id=None,
                email=email,
                password=pwd_context.hash(password),
                first_name="Platform",
                last_name="Admin",
                role=UserRole.ADMIN,
                is_active=True,
                is_platform_admin=True,
            )
        )
        db.commit()
        logger.info("Platform admin %s created", email)

    @staticmethod
    def _seed_dev_admin(db: Session) -> None:
        default = db.query(Institution).filter(Institution.slug == "default").first()
        if default is None:
            default = Institution(name="Default Institution", slug="default")
            db.add(default)
            db.flush()
        # Dev convenience only (never in the migration, never in production): ONCE per database the dev
        # institution gets the handwriting verification add-on so the feature can be tried locally.
        # After that the platform administrator controls it; it is not re-enabled on later starts.
        if not db.query(PlatformSetting).filter(PlatformSetting.key == "dev_seeded_addons").first():
            if HANDWRITING_VERIFICATION not in (default.addons or []):
                default.addons = list(default.addons or []) + [HANDWRITING_VERIFICATION]
            db.add(PlatformSetting(key="dev_seeded_addons", value="1"))
            db.commit()
        has_admin = (
            db.query(User.id)
            .filter(User.institution_id == default.id, User.role == UserRole.ADMIN, User.is_platform_admin.is_(False))
            .first()
        )
        if has_admin:
            return
        if db.query(User.id).filter(func.lower(User.email) == "admin@admin.com").first():
            return
        db.add(
            User(
                institution_id=default.id,
                email="admin@admin.com",
                password=pwd_context.hash("admin"),
                first_name="Admin",
                last_name="User",
                role=UserRole.ADMIN,
                is_active=True,
            )
        )
        db.commit()
        print("Dev admin admin@admin.com created in the default institution")
