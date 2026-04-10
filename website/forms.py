from django import forms
from .models import WebsiteAnnouncement


class WebsiteAnnouncementForm(forms.ModelForm):
    class Meta:
        model = WebsiteAnnouncement
        fields = [
            "badge_text",
            "title",
            "summary",
            "content",
            "image",
            "event_time_text",
            "button_text",
            "button_url",
            "is_active",
            "show_on_homepage",
            "show_on_ticker",
            "start_date",
            "end_date",
            "sort_order",
        ]
        widgets = {
            "badge_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Mfano: Tangazo"}),
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Kichwa cha tangazo"}),
            "summary": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Maelezo mafupi ya tangazo"}),
            "content": forms.Textarea(attrs={"class": "form-control", "rows": 5, "placeholder": "Maelezo ya ndani ya tangazo"}),
            "event_time_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Mfano: Jumapili hii • Baada ya ibada ya pili"}),
            "button_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Mfano: Soma zaidi"}),
            "button_url": forms.TextInput(attrs={"class": "form-control", "placeholder": "Mfano: /news/home/news/"}),
            "start_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "end_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "show_on_homepage": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "show_on_ticker": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
