"""V01: миграции применяются на базе с данными прошлой сборки."""
import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_existing_clients_get_default_remind_options():
    executor = MigrationExecutor(connection)
    executor.migrate([("accounts", "0001_initial")])
    apps = executor.loader.project_state([("accounts", "0001_initial")]).apps
    User = apps.get_model("accounts", "User")
    Profile = apps.get_model("accounts", "ClientProfile")
    user = User.objects.create(phone="+77011112233", first_name="Айгерим", last_name="Сапарова", role="client")
    Profile.objects.create(user=user, remind_hw_at="21:00")

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())

    from accounts.models import ClientProfile
    profile = ClientProfile.objects.get(user__phone="+77011112233")
    assert profile.remind_options == ["19:00", "20:00", "21:00"]
    assert profile.remind_hw_at == "21:00"
