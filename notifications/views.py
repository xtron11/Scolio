from django.shortcuts import render

from accounts.decorators import client_required


@client_required
def client_notifications(request):
    return render(request, "client/placeholder.html", {"title": "Уведомления"})
