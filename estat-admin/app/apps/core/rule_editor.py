from django import forms

from .models import FormRule


class RuleSpecWidget(forms.Textarea):
    template_name = 'admin/core/formrule/spec_widget.html'


class RuleEditorForm(forms.ModelForm):
    class Meta:
        model = FormRule
        fields = '__all__'
        widgets = {'spec': RuleSpecWidget(attrs={'rows': 14, 'spellcheck': 'false'})}

    def clean(self):
        cleaned = super().clean()
        version = cleaned.get('form_version')
        section = cleaned.get('section')
        if section and version and section.form_version_id != version.pk:
            self.add_error('section', "Bo‘lim tanlangan forma versiyasiga tegishli bo‘lishi kerak.")
        if 'spec' in cleaned and not isinstance(cleaned['spec'], dict):
            self.add_error('spec', "EL qoidasini JSON obyekti sifatida kiriting: { ... }.")
        return cleaned
