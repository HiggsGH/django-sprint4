from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.timezone import now
from django.views.generic import CreateView, DeleteView, UpdateView

from core.constants import POSTS_BY_PAGE
from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post

User = get_user_model()


def filtered_select_posts(posts):
    return posts.select_related(
        'author', 'category', 'location'
    ).filter(
        is_published=True,
        pub_date__lte=now(),
        category__is_published=True,
    )


def paginate(request, posts):
    return Paginator(posts, POSTS_BY_PAGE).get_page(request.GET.get('page'))


def index(request):
    post_list = filtered_select_posts(Post.objects).annotate(
        comment_count=Count('comments')
    ).order_by('-pub_date')
    return render(request, 'blog/index.html', {
        'page_obj': paginate(request, post_list)
    })


def post_detail(request, post_id):
    post = get_object_or_404(
        Post.objects.select_related('author', 'category', 'location'),
        id=post_id
    )
    is_visible = (
        post.is_published
        and post.pub_date <= now()
        and post.category is not None
        and post.category.is_published
    )
    if request.user != post.author and not is_visible:
        raise Http404
    return render(request, 'blog/detail.html', {
        'post': post,
        'comments': post.comments.select_related('author'),
        'form': CommentForm(),
    })


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True
    )
    post_list = filtered_select_posts(category.posts).annotate(
        comment_count=Count('comments')
    ).order_by('-pub_date')
    return render(request, 'blog/category.html', {
        'page_obj': paginate(request, post_list),
        'category': category
    })


def profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    post_list = profile_user.posts.select_related(
        'category', 'location'
    ).annotate(comment_count=Count('comments')).order_by('-pub_date')
    if request.user != profile_user:
        post_list = post_list.filter(
            is_published=True,
            pub_date__lte=now(),
            category__is_published=True,
        )
    return render(request, 'blog/profile.html', {
        'profile': profile_user,
        'page_obj': paginate(request, post_list)
    })


class AuthorRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.get_object().author != request.user:
            return redirect(
                'blog:post_detail', post_id=self.kwargs['post_id']
            )
        return super().dispatch(request, *args, **kwargs)


class PostCreateView(LoginRequiredMixin, CreateView):
    model = Post
    form_class = PostForm
    template_name = 'blog/create.html'

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            'blog:profile', kwargs={'username': self.request.user.username}
        )


class PostUpdateView(AuthorRequiredMixin, UpdateView):
    model = Post
    form_class = PostForm
    template_name = 'blog/create.html'
    pk_url_kwarg = 'post_id'

    def get_success_url(self):
        return reverse(
            'blog:post_detail', kwargs={'post_id': self.kwargs['post_id']}
        )


class PostDeleteView(AuthorRequiredMixin, DeleteView):
    model = Post
    template_name = 'blog/create.html'
    pk_url_kwarg = 'post_id'
    success_url = reverse_lazy('blog:index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = PostForm(instance=self.object)
        return context


class CommentCreateView(LoginRequiredMixin, CreateView):
    model = Comment
    form_class = CommentForm
    template_name = 'blog/detail.html'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.post_obj = get_object_or_404(Post, id=kwargs['post_id'])
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.post = self.post_obj
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return (
            reverse(
                'blog:post_detail',
                kwargs={'post_id': self.kwargs['post_id']}
            ) + '#comments'
        )


class CommentObjectMixin:
    model = Comment
    template_name = 'blog/comment.html'
    pk_url_kwarg = 'comment_id'
    context_object_name = 'comment'

    def get_object(self, queryset=None):
        return get_object_or_404(
            Comment,
            id=self.kwargs['comment_id'],
            post_id=self.kwargs['post_id']
        )

    def get_success_url(self):
        return reverse(
            'blog:post_detail', kwargs={'post_id': self.kwargs['post_id']}
        )


class CommentUpdateView(CommentObjectMixin, UpdateView):
    form_class = CommentForm

    def dispatch(self, request, *args, **kwargs):
        self.object = self.get_object()
        if request.method == 'POST' and self.object.author != request.user:
            return redirect(
                'blog:post_detail', post_id=self.kwargs['post_id']
            )
        return super().dispatch(request, *args, **kwargs)


class CommentDeleteView(CommentObjectMixin, DeleteView):
    def form_valid(self, form):
        if self.object.author != self.request.user:
            return redirect(
                'blog:post_detail', post_id=self.kwargs['post_id']
            )
        return super().form_valid(form)


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    model = User
    form_class = ProfileForm
    template_name = 'blog/user.html'

    def get_object(self, queryset=None):
        return self.request.user

    def get_success_url(self):
        return reverse(
            'blog:profile', kwargs={'username': self.request.user.username}
        )
