# forms.py
from django import forms
from settings.models import Cell
from .models import ChurchMember

YES_NO = (('True', 'Ndiyo'), ('False', 'Hapana'))

class ChurchMemberForm(forms.ModelForm):
    # UI inatumia UMRI badala ya DOB (hiari tu).
    age = forms.IntegerField(required=False, min_value=0, label="Umri")

    # Maswali ya ndiyo/hapana (ubatizo / kipaimara / meza ya Bwana)
    is_baptised = forms.TypedChoiceField(
        choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Umebatizwa?"
    )
    is_confirmed = forms.TypedChoiceField(
        choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Umepata Kipaimara?"
    )
    receives_holy_communion = forms.TypedChoiceField(
        choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Unashiriki Meza ya BWANA?"
    )

    class Meta:
        model = ChurchMember
        # USITUMIE exclude pamoja na fields. Tumia fields pekee:
        fields = [
            'full_name', 'date_of_birth', 'gender', 'phone_number', 'email', 'address',
            'cell', 'status',
            'is_baptised', 'date_of_baptism', 'baptism_certificate',
            'receives_holy_communion',
            'is_confirmed', 'date_confirmed', 'confirmation_certificate',
            'marital_status', 'date_of_marriage',
            'emergency_contact_name', 'emergency_contact_phone',
            'is_this_church_member_a_leader',
        ]
        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '👤 Jina Kamili',
                'style': 'border-radius: 50px; padding: 10px;',
            }),
            # DOB si lazima tena; UI yetu haitaitumia, lakini tumeiweka optional upande wa form
            'date_of_birth': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
                'style': 'border-radius: 50px; padding: 10px;',
            }),
            'gender': forms.Select(attrs={'class': 'form-control','style': 'border-radius: 50px; padding: 10px;'}),
            'phone_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '📞 255XXXXXXXXX',
                'style': 'border-radius: 50px; padding: 10px;',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': '📧 Barua Pepe (hiari)',
                'style': 'border-radius: 50px; padding: 10px;',
            }),
            # address = MTAA (readonly kwenye UI yetu – inajazwa na modal)
            'address': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '🏠 Chagua Mtaa',
                'readonly': 'readonly',
                'style': 'border-radius: 50px; padding: 10px;',
            }),
            'cell': forms.Select(attrs={'class': 'form-control','style': 'border-radius: 50px; padding: 10px;'}),
            'status': forms.Select(attrs={'class': 'form-control','style': 'border-radius: 50px; padding: 10px;'}),

            'date_of_baptism': forms.DateInput(attrs={'class': 'form-control','type': 'date','style': 'border-radius: 50px; padding: 10px;'}),
            'baptism_certificate': forms.ClearableFileInput(attrs={'class': 'form-control','style': 'border-radius: 15px; padding: 10px;'}),

            'date_confirmed': forms.DateInput(attrs={'class': 'form-control','type': 'date','style': 'border-radius: 50px; padding: 10px;'}),
            'confirmation_certificate': forms.ClearableFileInput(attrs={'class': 'form-control','style': 'border-radius: 15px; padding: 10px;'}),

            'marital_status': forms.Select(attrs={'class': 'form-control','style': 'border-radius: 50px; padding: 10px;'}),
            'date_of_marriage': forms.DateInput(attrs={'class': 'form-control','type': 'date','style': 'border-radius: 50px; padding: 10px;'}),

            'emergency_contact_name': forms.TextInput(attrs={'class': 'form-control','placeholder': '📛 Jina la Dharura','style': 'border-radius: 50px; padding: 10px;'}),
            'emergency_contact_phone': forms.TextInput(attrs={'class': 'form-control','placeholder': '📞 255XXXXXXXXX','style': 'border-radius: 50px; padding: 10px;'}),

            'is_this_church_member_a_leader': forms.CheckboxInput(attrs={'class': 'form-check-input','style': 'width: 20px; height: 20px;'}),
        }
        labels = {
            'date_of_birth': '🎂 Tarehe ya Kuzaliwa (si lazima)',
            'gender': '⚥ Jinsia',
            'cell': '🌍 Seli',
            'status': '🔵 Hali ya Msharika',
            'date_of_baptism': '🌊 Tarehe ya Ubatizo',
            'date_confirmed': '🕊️ Tarehe ya Kipaimara',
            'is_this_church_member_a_leader': '👑 Je, ni Kiongozi?',
            'date_of_marriage': '💍 Tarehe ya Ndoa',
            'address': '🏠 Mtaa',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Phone defaults
        self.fields['phone_number'].initial = '255'
        self.fields['emergency_contact_phone'].initial = '255'

        # Fanya DOB isiwe lazima
        if 'date_of_birth' in self.fields:
            self.fields['date_of_birth'].required = False

        # Panga cells vizuri (hiari)
        if 'cell' in self.fields:
            self.fields['cell'].queryset = Cell.objects.all().order_by('name')

        # Onyesha alama ya * kwa required
        for name, field in self.fields.items():
            if field.required:
                field.label_suffix = ' *'

    # Validations ndogo
    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number', '')
        if phone and not phone.startswith('255'):
            raise forms.ValidationError("Namba ya simu lazima ianze na '255'.")
        return phone

    def clean_emergency_contact_phone(self):
        phone = self.cleaned_data.get('emergency_contact_phone', '')
        if phone and not phone.startswith('255'):
            raise forms.ValidationError("Simu ya dharura lazima ianze na '255'.")
        return phone

    def clean(self):
        cleaned = super().clean()
        # Ikiwa ungependa kubadili 'age' → 'date_of_birth' takriban, unaweza kufanya hapa.
        # Kwa sasa tunaacha DOB hiari na hatuikokotoi.
        return cleaned


class UpdateChurchMemberForm(forms.ModelForm):
    # Endelea na Ndiyo/Hapana sawa na create
    is_baptised = forms.TypedChoiceField(choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Umebatizwa?")
    is_confirmed = forms.TypedChoiceField(choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Umepata Kipaimara?")
    receives_holy_communion = forms.TypedChoiceField(choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Unashiriki Meza ya BWANA?")

    class Meta:
        model = ChurchMember
        exclude = ['member_id', 'passport']  # hapa sawa, hatutumii fields
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'custom-input','placeholder': '👤 Jina Kamili'}),
            'date_of_birth': forms.DateInput(attrs={'class': 'custom-input','type': 'date'}),
            'gender': forms.Select(attrs={'class': 'custom-input'}),
            'phone_number': forms.TextInput(attrs={'class': 'custom-input','placeholder': '📞 255XXXXXXXXX'}),
            'email': forms.EmailInput(attrs={'class': 'custom-input','placeholder': '📧 Barua Pepe'}),
            'address': forms.TextInput(attrs={'class': 'custom-input','placeholder': '🏠 Mtaa','readonly': 'readonly'}),

            'cell': forms.Select(attrs={'class': 'custom-input'}),
            'status': forms.Select(attrs={'class': 'custom-input'}),

            'date_of_baptism': forms.DateInput(attrs={'class': 'custom-input','type': 'date'}),
            'baptism_certificate': forms.ClearableFileInput(attrs={'class': 'custom-file'}),

            'date_confirmed': forms.DateInput(attrs={'class': 'custom-input','type': 'date'}),
            'confirmation_certificate': forms.ClearableFileInput(attrs={'class': 'custom-file'}),

            'marital_status': forms.Select(attrs={'class': 'custom-input'}),
            'date_of_marriage': forms.DateInput(attrs={'class': 'custom-input','type': 'date'}),

            'emergency_contact_name': forms.TextInput(attrs={'class': 'custom-input','placeholder': '📛 Jina la Dharura'}),
            'emergency_contact_phone': forms.TextInput(attrs={'class': 'custom-input','placeholder': '📞 255XXXXXXXXX'}),
        }
        labels = {
            'date_of_birth': '🎂 Tarehe ya Kuzaliwa (si lazima)',
            'gender': '⚥ Jinsia',
            'cell': '🌍 Seli',
            'status': '🔵 Hali ya Msharika',
            'date_of_baptism': '🌊 Tarehe ya Ubatizo',
            'date_confirmed': '🕊️ Tarehe ya Kipaimara',
            'date_of_marriage': '💍 Tarehe ya Ndoa',
            'address': '🏠 Mtaa',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['phone_number'].initial = '255'
        self.fields['emergency_contact_phone'].initial = '255'
        if 'date_of_birth' in self.fields:
            self.fields['date_of_birth'].required = False
        if 'cell' in self.fields:
            self.fields['cell'].queryset = Cell.objects.all().order_by('name')
        for name, field in self.fields.items():
            if field.required:
                field.label_suffix = ' *'

    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number', '')
        if phone and not phone.startswith('255'):
            raise forms.ValidationError("Namba ya simu lazima ianze na '255'.")
        return phone

    def clean_emergency_contact_phone(self):
        phone = self.cleaned_data.get('emergency_contact_phone', '')
        if phone and not phone.startswith('255'):
            raise forms.ValidationError("Simu ya dharura lazima ianze na '255'.")
        return phone


class ChurchMemberPassportForm(forms.ModelForm):
    class Meta:
        model = ChurchMember
        fields = ['passport']
        widgets = {
            'passport': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'style': 'border-radius: 50px; padding: 15px; width: 100%; box-sizing: border-box; border: 1px solid #ccc; background-color: #f9f9f9; font-size: 16px; outline: none;',
            }),
        }
        labels = {'passport': '🖼️ Pakia Picha ya Passport'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['passport'].widget.attrs.update({'title': 'Chagua faili la passport'})


class ChurchMemberSignupForm(forms.ModelForm):
    # Ili UI yako iwe consistent, tumia TypedChoiceFields hapa pia
    is_baptised = forms.TypedChoiceField(choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Umebatizwa?")
    is_confirmed = forms.TypedChoiceField(choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Umepata Kipaimara?")
    receives_holy_communion = forms.TypedChoiceField(choices=YES_NO, coerce=lambda v: v == 'True', required=False, label="Unashiriki Meza ya BWANA?")

    class Meta:
        model = ChurchMember
        fields = [
            'full_name', 'date_of_birth', 'gender', 'phone_number', 'email', 'address', 'cell',
            'is_baptised', 'date_of_baptism', 'baptism_certificate',
            'receives_holy_communion',
            'is_confirmed', 'date_confirmed', 'confirmation_certificate',
            'marital_status', 'date_of_marriage',
            'emergency_contact_name', 'emergency_contact_phone', 'passport'
        ]
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'iphone-field', 'placeholder': 'mf. John Middle Doe'}),
            'date_of_birth': forms.DateInput(attrs={'class': 'iphone-field', 'type': 'date', 'placeholder': 'Chagua tarehe ya kuzaliwa (hiari)'}),
            'gender': forms.Select(attrs={'class': 'iphone-field', 'placeholder': 'Chagua jinsia'}),
            'phone_number': forms.TextInput(attrs={'class': 'iphone-field', 'placeholder': 'mf. 255712345678', 'value': '255'}),
            'email': forms.EmailInput(attrs={'class': 'iphone-field', 'placeholder': 'mf. john.doe@gmail.com'}),
            'address': forms.TextInput(attrs={'class': 'iphone-field', 'placeholder': 'Chagua Mtaa', 'readonly': 'readonly'}),
            'cell': forms.Select(attrs={'class': 'iphone-field', 'placeholder': 'Chagua seli'}),
            'date_of_baptism': forms.DateInput(attrs={'class': 'iphone-field', 'type': 'date', 'placeholder': 'Tarehe ya ubatizo (hiari)'}),
            'baptism_certificate': forms.FileInput(attrs={'class': 'iphone-field'}),
            'date_confirmed': forms.DateInput(attrs={'class': 'iphone-field', 'type': 'date', 'placeholder': 'Tarehe ya kipaimara (hiari)'}),
            'confirmation_certificate': forms.FileInput(attrs={'class': 'iphone-field'}),
            'marital_status': forms.Select(attrs={'class': 'iphone-field'}),
            'date_of_marriage': forms.DateInput(attrs={'class': 'iphone-field', 'type': 'date'}),
            'emergency_contact_name': forms.TextInput(attrs={'class': 'iphone-field', 'placeholder': 'mf. Jane Middle Doe'}),
            'emergency_contact_phone': forms.TextInput(attrs={'class': 'iphone-field', 'placeholder': 'mf. 255798765432', 'value': '255'}),
            'passport': forms.FileInput(attrs={'class': 'iphone-field'}),
        }
        labels = {
            'date_of_birth': '🎂 Tarehe ya Kuzaliwa (si lazima)',
            'gender': '⚥ Jinsia',
            'cell': '🌍 Seli',
            'is_baptised': '🌊 Umebatizwa?',
            'date_of_baptism': '🌊 Tarehe ya Ubatizo',
            'is_confirmed': '🕊️ Umepata Kipaimara?',
            'date_confirmed': '🕊️ Tarehe ya Kipaimara',
            'date_of_marriage': '💍 Tarehe ya Ndoa',
            'address': '🏠 Mtaa',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['is_baptised'].label = 'Umebatizwa?'
        self.fields['is_confirmed'].label = 'Umepata Kipaimara?'
        if 'date_of_birth' in self.fields:
            self.fields['date_of_birth'].required = False
        if 'cell' in self.fields:
            self.fields['cell'].queryset = Cell.objects.all().order_by('name')

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get('phone_number', '')
        if phone_number and not phone_number.startswith('255'):
            raise forms.ValidationError("Namba ya simu lazima ianze na '255'.")
        return phone_number

    def clean_emergency_contact_phone(self):
        phone = self.cleaned_data.get('emergency_contact_phone', '')
        if phone and not phone.startswith('255'):
            raise forms.ValidationError("Simu ya dharura lazima ianze na '255'.")
        return phone
