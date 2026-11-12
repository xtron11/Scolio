"""F1 — ремонт ветки по код-ревью: заголовок смены типа, родительный падеж, род в «прислал(а)»."""
import pytest
from django.urls import reverse

from accounts import services as account_services
from accounts.models import LessonType, User


# ---------- смена типа занятий в ленте клиентки ----------

def test_lesson_type_change_has_own_title_in_client_feed(client, client_user):
    account_services.change_lesson_type(client_user, LessonType.GROUP)
    client.force_login(client_user)
    html = client.get(reverse("client_notifications")).content.decode()
    assert "Инструктор перевёл вас в группу" in html
    assert ">Сменился тип занятий<" in html
    assert "Новые окна на неделю" not in html


def test_legacy_lesson_type_row_shown_with_lesson_title(client, client_user):
    """Старые строки (до своего вида) лежат как slots_opened — показываются с заголовком про тип, текст не трогается."""
    from notifications.models import Notification

    Notification.objects.create(user=client_user, kind=Notification.Kind.SLOTS_OPENED, link="/booking/",
                                text="Инструктор перевёл вас на индивидуальные занятия. Теперь вам видны индивидуальные окна.")
    client.force_login(client_user)
    html = client.get(reverse("client_notifications")).content.decode()
    assert ">Сменился тип занятий<" in html and "Новые окна на неделю" not in html


# ---------- родительный падеж ----------

def _u(first, last=""):
    return User(first_name=first, last_name=last)


@pytest.mark.parametrize("first, last, expected", [
    ("Ержан", "Ахметов", "Ержана"),
    ("Тимур", "Ким", "Тимура"),
    ("Сергей", "Петров", "Сергея"),
    ("Алия", "Иванова", "Алии"),
    ("Мария", "Петрова", "Марии"),
    ("Ольга", "Ким", "Ольги"),
    ("Анна", "Смирнова", "Анны"),
    ("Асель", "Бекова", "Асель"),
    ("Айгерим", "Сапарова", "Айгерим"),
    ("", "", ""),
])
def test_genitive_name(first, last, expected):
    from core.grammar import genitive_name

    assert genitive_name(_u(first, last)) == expected
