from django.urls import path
from . import views, admin_views, librarian_views

urlpatterns = [
    # public
    path('', views.home, name='home'),
    # path('test-db/', views.test_db, name='test_db'),

    path('login/', views.user_login, name='login'),
    path('admin-login/', views.admin_login, name='admin_login'),
    path('register/', views.register, name='register'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('logout/', views.logout, name='logout'),

    # public data
    path('genres/', views.get_all_genres, name='genres'),
    path('books/', views.get_all_books, name='books'),
    path('members/', views.get_all_members, name='members'),
    path('branches/', views.get_all_branches, name='branches'),
    path('authors/', views.get_all_authors, name='authors'),
    path('add-author/', views.add_author, name='add_author'),

    # member
    path('apply-membership/', views.apply_membership, name='apply_membership'),
    path('application-status/', views.application_status, name='application_status'),

    path('reserve/<int:book_id>/', views.reserve_book, name='reserve_book'),
    path('my-reservations/', views.my_reservations, name='my_reservations'),
    path('cancel-reservation/<int:reservation_id>/', views.cancel_reservation, name='cancel_reservation'),
    path('my-borrowings/', views.my_borrowings, name='my_borrowings'),

    # notifications
    path('notifications/', views.user_notifications, name='user_notifications'),
    path('member-notifications/', views.member_notifications, name='member_notifications'),


    # librarian
    path('librarian/', librarian_views.librarian_dashboard, name='librarian_dashboard'),
    path('librarian/create-user/', librarian_views.librarian_create_user, name='librarian_create_user'),

    path('librarian/applications/', librarian_views.librarian_applications, name='librarian_applications'),
    path('librarian/applications/<int:application_id>/', librarian_views.librarian_application_view, name='librarian_application_view'),
    path('librarian/applications/<int:application_id>/approve/', librarian_views.librarian_application_approve, name='librarian_application_approve'),
    path('librarian/applications/<int:application_id>/reject/', librarian_views.librarian_application_reject, name='librarian_application_reject'),

    path('librarian/members/', librarian_views.librarian_members, name='librarian_members'),
    path('librarian/members/<int:member_id>/renew/', librarian_views.librarian_member_renew, name='librarian_member_renew'),
    path('librarian/members/<int:member_id>/cancel/', librarian_views.librarian_member_cancel, name='librarian_member_cancel'),

    path('librarian/borrowings/', librarian_views.librarian_borrowings, name='librarian_borrowings'),
    path('librarian/borrowings/issue/', librarian_views.librarian_issue_book, name='librarian_issue_book'),
    path('librarian/borrowings/<int:issue_id>/return/', librarian_views.librarian_return_book, name='librarian_return_book'),
    path('librarian/fines/', librarian_views.librarian_fines, name='librarian_fines'),
    path('librarian/fines/<int:fine_id>/settle/', librarian_views.librarian_fine_settle, name='librarian_fine_settle'),
    
    path('librarian/reservations/', librarian_views.librarian_reservations, name='librarian_reservations'),
    path('librarian/reservations/<int:reservation_id>/fulfill/', librarian_views.librarian_fulfill_reservation, name='librarian_fulfill_reservation'),
    path('librarian/reservations/<int:reservation_id>/accept/', librarian_views.librarian_accept_reservation, name='librarian_accept_reservation'),
    path('librarian/reservations/<int:reservation_id>/cancel/', librarian_views.librarian_cancel_reservation, name='librarian_cancel_reservation'),
    
    path('librarian/books/', librarian_views.librarian_books, name='librarian_books'),
    path('librarian/books/<int:book_id>/', librarian_views.librarian_book_detail, name='librarian_book_detail'),
    path('librarian/books/<int:book_id>/add-copy/', librarian_views.librarian_add_copy, name='librarian_add_copy'),

    path('librarian/notifications/', librarian_views.librarian_notifications, name='librarian_notifications'),


    # admin panel
    path('admin/', admin_views.admin_dashboard, name='admin_dashboard'),

    path('admin/users/', admin_views.admin_users, name='admin_users'),
    path('admin/users/add/', admin_views.admin_user_add, name='admin_user_add'),
    path('admin/users/<int:user_id>/edit/', admin_views.admin_user_edit, name='admin_user_edit'),
    path('admin/users/<int:user_id>/toggle/', admin_views.admin_user_toggle, name='admin_user_toggle'),
    path('admin/users/<int:user_id>/delete/', admin_views.admin_user_delete, name='admin_user_delete'),

    path('admin/members/', admin_views.admin_members, name='admin_members'),
    path('admin/members/<int:member_id>/edit/', admin_views.admin_member_edit, name='admin_member_edit'),
    path('admin/members/<int:member_id>/renew/', admin_views.admin_member_renew, name='admin_member_renew'),

    path('admin/books/', admin_views.admin_books, name='admin_books'),
    path('admin/books/add/', admin_views.admin_book_add, name='admin_book_add'),
    path('admin/books/<int:book_id>/edit/', admin_views.admin_book_edit, name='admin_book_edit'),
    path('admin/books/<int:book_id>/copies/', admin_views.admin_book_copies, name='admin_book_copies'),
    path('admin/books/<int:book_id>/copies/add/', admin_views.admin_book_copy_add, name='admin_book_copy_add'),

    path('admin/borrowings/', admin_views.admin_borrowings, name='admin_borrowings'),
    path('admin/borrowings/<int:issue_id>/return/', admin_views.admin_borrowing_return, name='admin_borrowing_return'),
    path('admin/reservations/', admin_views.admin_reservations, name='admin_reservations'),
    path('admin/reservations/<int:reservation_id>/cancel/', admin_views.admin_reservation_cancel, name='admin_reservation_cancel'),
    path('admin/reservations/<int:reservation_id>/fulfill/', admin_views.admin_reservation_fulfill, name='admin_reservation_fulfill'),
    path('admin/reservations/<int:reservation_id>/accept/', admin_views.admin_reservation_accept, name='admin_reservation_accept'),
    path('admin/fines/', admin_views.admin_fines, name='admin_fines'),
    path('admin/fines/<int:fine_id>/settle/', admin_views.admin_fine_settle, name='admin_fine_settle'),

    path('admin/branches/', admin_views.admin_branches, name='admin_branches'),
    path('admin/branches/add/', admin_views.admin_branch_add, name='admin_branch_add'),
    path('admin/branches/<int:branch_id>/edit/', admin_views.admin_branch_edit, name='admin_branch_edit'),
    path('admin/genres/', admin_views.admin_genres, name='admin_genres'),
    path('admin/publishers/', admin_views.admin_publishers, name='admin_publishers'),
    path('admin/authors/', admin_views.admin_authors, name='admin_authors'),

    path('admin/reports/', admin_views.admin_reports, name='admin_reports'),
    path('admin/applications/', admin_views.admin_applications, name='admin_applications'),
    path('admin/applications/<int:application_id>/', admin_views.admin_application_view, name='admin_application_view'),
    path('admin/applications/<int:application_id>/approve/', admin_views.admin_application_approve, name='admin_application_approve'),
    path('admin/applications/<int:application_id>/reject/', admin_views.admin_application_reject, name='admin_application_reject'),

    path('admin/notifications/', admin_views.admin_notifications, name='admin_notifications'),
    path('admin/audit-logs/', admin_views.admin_audit_logs, name='admin_audit_logs'),
]