from django.shortcuts import render

from accounts.decorators import client_required, coach_required


@client_required
def client_homework(request):
    return render(request, "client/placeholder.html", {"title": "Домашки"})


@coach_required
def coach_review(request):
    return render(request, "coach/placeholder.html", {"title": "Проверка ДЗ"})
