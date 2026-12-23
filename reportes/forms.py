from django import forms

from dashboard.models import ReportExpense


class ReportExpenseForm(forms.ModelForm):
    class Meta:
        model = ReportExpense
        fields = [
            'category',
            'concept',
            'amount',
            'expense_date',
            'recipient',
            'notes',
            'receipt',
        ]
        widgets = {
            'expense_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount <= 0:
            raise forms.ValidationError('El monto debe ser mayor a cero.')
        return amount

    def clean_receipt(self):
        receipt = self.cleaned_data.get('receipt')
        if not receipt:
            return receipt

        allowed_extensions = {'pdf', 'jpg', 'jpeg', 'png', 'webp'}
        extension = receipt.name.rsplit('.', 1)[-1].lower() if '.' in receipt.name else ''
        if extension not in allowed_extensions:
            raise forms.ValidationError('El comprobante debe ser PDF, JPG, PNG o WEBP.')
        if receipt.size > 5 * 1024 * 1024:
            raise forms.ValidationError('El comprobante no puede pesar más de 5 MB.')
        return receipt
