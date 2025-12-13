"""
Sample Users Seeder
Creates faculty and student users for testing
"""

from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.user import User
from app.utils.constant.globals import UserRole

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def seed_sample_users():
    """Create sample faculty and student users"""
    db = SessionLocal()
    
    try:
        # Faculty members
        faculty_users = [
            {
                "email": "john.smith@university.com",
                "password": "faculty123",
                "first_name": "John",
                "last_name": "Smith",
                "role": UserRole.FACULTY,
            },
            {
                "email": "sarah.johnson@university.com",
                "password": "faculty123",
                "first_name": "Sarah",
                "last_name": "Johnson",
                "role": UserRole.FACULTY,
            },
        ]
        
        # Student users
        student_users = [
            {
                "email": "alice.brown@student.com",
                "password": "student123",
                "first_name": "Alice",
                "last_name": "Brown",
                "role": UserRole.STUDENT,
            },
            {
                "email": "bob.wilson@student.com",
                "password": "student123",
                "first_name": "Bob",
                "last_name": "Wilson",
                "role": UserRole.STUDENT,
            },
            {
                "email": "charlie.davis@student.com",
                "password": "student123",
                "first_name": "Charlie",
                "last_name": "Davis",
                "role": UserRole.STUDENT,
            },
            {
                "email": "diana.miller@student.com",
                "password": "student123",
                "first_name": "Diana",
                "last_name": "Miller",
                "role": UserRole.STUDENT,
            },
            {
                "email": "emily.taylor@student.com",
                "password": "student123",
                "first_name": "Emily",
                "last_name": "Taylor",
                "role": UserRole.STUDENT,
            },
        ]
        
        all_users = faculty_users + student_users
        created_count = 0
        
        for user_data in all_users:
            # Check if user already exists
            existing_user = db.query(User).filter(User.email == user_data["email"]).first()
            
            if not existing_user:
                hashed_password = pwd_context.hash(user_data["password"])
                new_user = User(
                    email=user_data["email"],
                    password=hashed_password,
                    first_name=user_data["first_name"],
                    last_name=user_data["last_name"],
                    role=user_data["role"],
                    is_active=True,
                )
                db.add(new_user)
                created_count += 1
                print(f"✓ Created {user_data['role'].value}: {user_data['email']}")
            else:
                print(f"- Skipped (exists): {user_data['email']}")
        
        db.commit()
        print(f"\n✅ Successfully created {created_count} new users!")
        print(f"\n📊 Database now contains:")
        print(f"   - {len(faculty_users)} Faculty members")
        print(f"   - {len(student_users)} Students")
        print(f"   - 1 Admin (admin@admin.com)")
        
        print(f"\n🔑 Default passwords:")
        print(f"   - Admin: admin")
        print(f"   - Faculty: faculty123")
        print(f"   - Students: student123")
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    print("=" * 50)
    print("Sample Users Seeder")
    print("=" * 50)
    print()
    seed_sample_users()
    print()
    print("=" * 50)
