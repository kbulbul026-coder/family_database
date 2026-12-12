import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import generic

from .forms import (
    EducationForm,
    IdentyUpdateForm,
    JharsewaForm,
    ProfileUpdateForm,
    UserRegisterForm,
    UserUpdateForm,
)
from .models import Education, Identy, Jharsewa, Person


def _get_user_person(user):
    """Return the Person linked to `user`, creating one if missing."""
    person, _ = Person.objects.get_or_create(django_username=user)
    return person


def _get_owned_object_or_404(model_class, user, pk):
    """Fetch `model_class` record owned by `user`'s Person (or any if superuser)."""
    if user.is_superuser:
        return get_object_or_404(model_class, pk=pk)
    person = _get_user_person(user)
    return get_object_or_404(model_class, pk=pk, person=person)


def _handle_child_create(request, form_class, template_name, context_key, success_message):
    """Shared handler for creating a Person-owned child record."""
    if request.method == 'POST':
        form = form_class(request.POST, request.FILES)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.person = _get_user_person(request.user)
            obj.save()
            messages.success(request, success_message)
            return redirect('home')
    else:
        form = form_class()
    return render(request, template_name, {context_key: form})


def _handle_child_update(request, model_class, form_class, template_name, context_key, pk, success_message):
    """Shared handler for updating a Person-owned child record with IDOR check."""
    instance = _get_owned_object_or_404(model_class, request.user, pk)
    if request.method == 'POST':
        form = form_class(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.person = instance.person
            obj.save()
            messages.success(request, success_message)
            return redirect('home')
    else:
        form = form_class(instance=instance)
    return render(request, template_name, {context_key: form})


def _handle_child_delete(request, model_class, pk, success_message):
    """Shared handler for deleting a Person-owned child record with IDOR check."""
    instance = _get_owned_object_or_404(model_class, request.user, pk)
    if request.method == 'POST':
        instance.delete()
        messages.success(request, success_message)
        return redirect('home')
    return render(request, 'person/id_del.html', {})


class PersonListView(LoginRequiredMixin, UserPassesTestMixin, generic.ListView):
    model = Person

    def test_func(self):
        return self.request.user.is_superuser


class PersonDetailView(LoginRequiredMixin, generic.DetailView):
    model = Person

    def get_queryset(self):
        if self.request.user.is_superuser:
            return Person.objects.all()
        return Person.objects.filter(django_username=self.request.user)


def index(request):
    """View function for home page of site."""
    num_person = Person.objects.count()
    num_id = Identy.objects.count()
    num_jhar = Jharsewa.objects.count()
    num_edu = Education.objects.count()

    num_visits = request.session.get('num_visits', 0)
    request.session['num_visits'] = num_visits + 1

    context = {
        'num_person': num_person,
        'num_id': num_id,
        'num_jhar': num_jhar,
        'num_edu': num_edu,
        'num_visits': num_visits,
    }
    return render(request, 'person/index.html', context=context)


def register(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your account has been created! You are now able to log in')
            return redirect('login')
    else:
        form = UserRegisterForm()
    return render(request, 'person/register.html', {'form': form})


@login_required
def profile(request):
    person = _get_user_person(request.user)
    if request.method == 'POST':
        u_form = UserUpdateForm(request.POST, instance=request.user)
        p_form = ProfileUpdateForm(request.POST, request.FILES, instance=person)
        if u_form.is_valid() and p_form.is_valid():
            updated_person = p_form.save(commit=False)
            updated_person.django_username = request.user
            updated_person.save()
            u_form.save()
            messages.success(request, 'Your account has been updated!')
            return redirect('home')
    else:
        u_form = UserUpdateForm(instance=request.user)
        p_form = ProfileUpdateForm(instance=person)

    return render(request, 'person/profile.html', {'u_form': u_form, 'p_form': p_form})


@login_required
def identy(request):
    return _handle_child_create(
        request,
        IdentyUpdateForm,
        'person/identy.html',
        'i_form',
        'Your account id has been updated!',
    )


@login_required
def jharsewa(request):
    return _handle_child_create(
        request,
        JharsewaForm,
        'person/jharsewa.html',
        'form',
        'Your Jharsewa certificate has been added!',
    )


@login_required
def edu(request):
    return _handle_child_create(
        request,
        EducationForm,
        'person/edu.html',
        'form',
        'Your education record has been added!',
    )


@login_required
def idupdate(request, pk):
    return _handle_child_update(
        request,
        Identy,
        IdentyUpdateForm,
        'person/identy.html',
        'i_form',
        pk,
        'Your identity record has been updated!',
    )


@login_required
def jharupdate(request, pk):
    return _handle_child_update(
        request,
        Jharsewa,
        JharsewaForm,
        'person/jharsewa.html',
        'form',
        pk,
        'Your Jharsewa certificate has been updated!',
    )


@login_required
def eduupdate(request, pk):
    return _handle_child_update(
        request,
        Education,
        EducationForm,
        'person/edu.html',
        'form',
        pk,
        'Your education record has been updated!',
    )


@login_required
def id_del(request, pk):
    return _handle_child_delete(request, Identy, pk, 'Your identity record has been deleted!')


@login_required
def jhar_del(request, pk):
    return _handle_child_delete(request, Jharsewa, pk, 'Your Jharsewa certificate has been deleted!')


@login_required
def edu_del(request, pk):
    return _handle_child_delete(request, Education, pk, 'Your education record has been deleted!')


@login_required
def home(request):
    person = _get_user_person(request.user)
    return render(request, 'person/detail.html', {'person': person})


@login_required
def pdf(request, pk):
    identy_obj = _get_owned_object_or_404(Identy, request.user, pk)
    if not identy_obj.idcard:
        raise Http404('No document uploaded for this identity record.')

    content_type, _ = mimetypes.guess_type(identy_obj.idcard.name)
    try:
        with identy_obj.idcard.open('rb') as doc_file:
            data = doc_file.read()
    except FileNotFoundError as exc:
        raise Http404('Document file not found.') from exc

    response = HttpResponse(data, content_type=content_type or 'application/pdf')
    response['Content-Disposition'] = 'inline;'
    return response
