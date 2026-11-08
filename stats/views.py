from django.shortcuts import render

from accounts.decorators import client_required, coach_required


@client_required
def client_progress(request):
    return render(request, "client/placeholder.html", {"title": "Прогресс"})


@coach_required
def coach_clients(request):
    return render(request, "coach/placeholder.html", {"title": "Клиенты и статистика"})
