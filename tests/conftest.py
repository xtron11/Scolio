import pytest

from accounts.models import ClientProfile, LessonType, User


@pytest.fixture(autouse=True)
def _fast_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def make_client(db):
    def _make(phone="+77011112233", password="secret-pass", first_name="Айгерим", last_name="Сапарова",
              lesson_type=LessonType.INDIVIDUAL, **profile):
        user = User.objects.create_user(phone, password, first_name=first_name, last_name=last_name,
                                        role=User.Role.CLIENT)
        ClientProfile.objects.create(user=user, lesson_type=lesson_type, **profile)
        return user
    return _make


@pytest.fixture
def client_user(make_client):
    return make_client()


@pytest.fixture
def coach_user(db):
    return User.objects.create_user("+77019998877", "coach-pass", first_name="Алия", last_name="Иванова",
                                    role=User.Role.COACH)
