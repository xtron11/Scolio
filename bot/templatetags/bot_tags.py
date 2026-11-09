from django import template

from bot import services

register = template.Library()


@register.simple_tag
def bot_configured() -> bool:
    return services.is_configured()
