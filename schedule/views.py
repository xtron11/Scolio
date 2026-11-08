from django.shortcuts import render

from accounts.decorators import client_required, coach_required
from core import timeutil


@client_required
def client_booking(request):
    return render(request, "client/placeholder.html", {
        "title": f"Привет, {request.user.first_name}",
        "subtitle": "Выберите день и время тренировки",
    })


@coach_required
def coach_today(request):
    return render(request, "coach/placeholder.html", {
        "kicker": timeutil.today(),
        "title": f"Добрый день, {request.user.first_name}",
    })


@coach_required
def coach_create_slots(request):
    return render(request, "coach/placeholder.html", {"title": "Создать запись"})
