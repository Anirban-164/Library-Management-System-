from django.http import JsonResponse
from django.shortcuts import render, redirect
from .db_utils import *
from functools import wraps
from datetime import datetime

#admin access decorator
def admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user_id = request.session.get('user_id')
        user_role = request.session.get('user_role')

        if not user_id:
            return redirect('login')

        if user_role != 'ADMIN':
            return render(request, 'admin/access_denied.html')

        return view_func(request, *args, **kwargs)
    return wrapper

#admin/librarian access
def librarian_or_admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user_id = request.session.get('user_id')
        user_role = request.session.get('user_role')

        if not user_id:
            return redirect('login')

        if user_role not in ['ADMIN', 'LIBRARIAN']:
            return render(request, 'admin/access_denied.html', {
                'message': 'This feature is only accessible to librarians and administrators.'
            })

        return view_func(request, *args, **kwargs)
    return wrapper

#filter constants
BORROWING_FILTERS = {
    'all': '1=1',
    'overdue':"status = 'OVERDUE'",
    'active' : 'return_date IS NULL'
}

FINE_FILTERS = {
    'all' : '1=1',
    'unpaid':'settled = 0',
    'paid':'settled = 1'
}

APPLICATION_FILTERS = {
    'all': '1=1',
    'pending':"status = 'PENDING'",
    'approved' : "status = 'APPROVED'",
    'rejected' : "status = 'REJECTED'"
}

RESERVATION_FILTERS = {
    'all' : '1=1',
    'active' : "status IN ('ACTIVE', 'ACCEPTED')",
    'fulfilled': "status = 'FULFILLED'",
    'cancelled' : "status IN ('CANCELLED','EXPIRED')"
}

#Admin dashboard
@admin_required
def admin_dashboard(request):
    stats = execute_single("SELECT * FROM vw_admin_dashboard_stats") or {}
    try:
        recent_borrowings = execute_query("""
            SELECT issue_id, member_name AS full_name, book_title AS title, issue_date
            FROM vw_borrowings
            ORDER BY issue_date DESC
            FETCH FIRST 5 ROWS ONLY
        """)
    except Exception:
        recent_borrowings = []

    try:
        recent_members = execute_query("""
            SELECT member_id, full_name, card_number, activation_date
            FROM vw_members
            ORDER BY activation_date DESC
            FETCH FIRST 5 ROWS ONLY
        """)
    except Exception:
        recent_members = []

    return render(request, 'admin/dashboard.html', {
        'stats': stats,
        'recent_borrowings': recent_borrowings,
        'recent_members': recent_members
    })


# users
@admin_required
def admin_users(request):
    users = execute_query("""
        SELECT user_id, full_name, email, role_name, is_active, create_time
        FROM vw_users ORDER BY user_id DESC
    """)

    roles = execute_query("SELECT role_id, role_name FROM roles ORDER BY role_id")

    message = request.session.pop('message',None)
    error = request.session.pop('error',None)

    return render(request, 'admin/users.html', {
        'users': users,
        'roles': roles,
        'message': message,
        'error': error
    })


@admin_required
@transaction.atomic
def admin_user_edit(request, user_id):
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        role_id = request.POST.get('role')
        is_active = request.POST.get('is_active') == '1'
        new_password = request.POST.get('new_password', '').strip()

        try:
            current_user = execute_single("""
                SELECT role_id, role_name FROM vw_users WHERE user_id = :user_id
            """, {'user_id': user_id})

            new_role = execute_single("""
                SELECT role_name FROM roles WHERE role_id = :role_id
            """, {'role_id': role_id})

            if new_password:
                run_command("""
                    UPDATE users
                    SET full_name = :full_name, email = :email, role = :role_id, is_active = :is_active, password = :password
                    WHERE user_id = :user_id
                """, {
                    'full_name': full_name,
                    'email': email,
                    'role_id': role_id,
                    'is_active': 1 if is_active else 0,
                    'password': new_password,
                    'user_id': user_id
                })
            else:
                run_command("""
                    UPDATE users
                    SET full_name = :full_name, email = :email, role = :role_id, is_active = :is_active
                    WHERE user_id = :user_id
                """, {
                    'full_name': full_name,
                    'email': email,
                    'role_id': role_id,
                    'is_active': 1 if is_active else 0,
                    'user_id': user_id
                })

            if new_role:
                new_role_name = new_role['ROLE_NAME']
                if current_user:
                    old_role_name = current_user['ROLE_NAME']
                else:
                    old_role_name = None    

                member = execute_single("""
                    SELECT member_id FROM members WHERE user_id = :user_id
                """, {'user_id': user_id})

                if new_role_name == 'MEMBER':
                    if member:
                        run_command("""
                            UPDATE members SET membership_status = 1
                            WHERE user_id = :user_id
                        """, {'user_id': user_id})
                    else:
                        card_number = call_function('fn_next_card_number', str)

                        default_type = execute_single(
                            "SELECT type_id FROM membership_types ORDER BY membership_fee FETCH FIRST 1 ROW ONLY")
                        type_id = default_type['TYPE_ID'] if default_type else 1

                        run_command("""
                            INSERT INTO members (user_id, card_number, phone, type_id,
                            membership_status, activation_date, expiry_date)
                            VALUES (:user_id, :card_number, 'N/A', :type_id,
                                    1, SYSDATE, ADD_MONTHS(SYSDATE, 12))
                        """, {
                            'user_id': user_id,
                            'card_number': card_number,
                            'type_id': type_id
                        })

                elif old_role_name == 'MEMBER' and new_role_name != 'MEMBER':
                    # Trigger trg_remove_member_on_role_change handles cleanup
                    pass
                request.session['message'] = 'User updated successfully'
        except Exception as e:
            request.session['error'] = str(e)
        return redirect('admin_users')    

    user = execute_single("""
        SELECT user_id, full_name, email, role_id, role_name, is_active
        FROM vw_users WHERE user_id = :user_id
    """, {'user_id': user_id})

    if not user:
        request.session['error'] = 'User not found'
        return redirect('admin_users')
    
    role = execute_query("SELECT role_id, role_name FROM roles ORDER BY role_id")

    member_info = execute_single("""
        SELECT m.member_id, m.card_number, m.membership_status
        FROM members m WHERE m.user_id = :user_id
    """, {'user_id': user_id})

    return render(request, 'admin/user_edit.html', {
        'user': user,
        'roles': role,
        'member_info': member_info
    })


@admin_required
def admin_user_add(request):
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()
        role_id = request.POST.get('role')
        is_active = request.POST.get('is_active') == '1'

        try:
            execute_command("""
                INSERT INTO users (full_name, email, password, role, is_active)
                VALUES (:full_name, :email, :password, :role_id, :is_active)
            """, {
                'full_name': full_name,
                'email': email,
                'password': password,
                'role_id': role_id,
                'is_active': 1 if is_active else 0
            })
            request.session['message'] = 'User added successfully'
        except Exception as e:
            error = str(e)
            if 'unique constraint' in error.lower():
                error = 'Email already exists'
            request.session['error'] = error

        return redirect('admin_users')    #has separate link to urls.py

    roles = execute_query("SELECT role_id, role_name FROM roles ORDER BY role_id")
    return render(request, 'admin/user_add.html', {'roles': roles})


@admin_required
def admin_user_toggle(request, user_id):
    try:
        execute_command("""
            UPDATE users SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END
            WHERE user_id = :user_id
        """, {'user_id': user_id})
        request.session['message'] = 'User status updated'
    except Exception as e:
        request.session['error'] = str(e)
    return redirect('admin_users') # Has separate name in urls.py    


@admin_required
def admin_user_delete(request, user_id):
    try:
        member = execute_single("SELECT member_id FROM members WHERE user_id = :user_id", {'user_id': user_id})

        if member:
            execute_command("UPDATE users SET is_active = 0 WHERE user_id = :user_id", {'user_id': user_id})
            request.session['message'] = "User deactivated (has member records)"
            return redirect('admin_users')
        else:
            execute_command("DELETE FROM users WHERE user_id = :user_id", {'user_id': user_id})
            request.session['message'] = 'User deleted successfully'
            return redirect('admin_users')
    except Exception as e:
        request.session['error'] = str(e)
        return redirect('admin_users')

#Member management
@admin_required
def admin_members(request):
    members = execute_query("""
        SELECT member_id, card_number, full_name, email,
               phone, type_name, membership_status,
               activation_date, expiry_date
        FROM vw_members ORDER BY member_id DESC
    """)

    message = request.session.pop('message',None)
    error = request.session.pop('error',None)

    return render(request, 'admin/members.html', {
        'members': members,
        'message': message,
        'error': error
    })


@admin_required
def admin_member_edit(request, member_id):
    if request.method == 'POST':
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        type_id = request.POST.get('type_id')
        membership_status = request.POST.get('membership_status') == '1'
        expiry_date = request.POST.get('expiry_date')

        try:
            execute_command("""
                UPDATE members
                SET phone = :phone, address = :address, type_id = :type_id,
                    membership_status = :status, expiry_date = TO_DATE(:expiry_date, 'YYYY-MM-DD')
                WHERE member_id = :member_id
            """, {
                'phone': phone,
                'address': address,
                'type_id': type_id,
                'status': 1 if membership_status else 0,
                'expiry_date': expiry_date,
                'member_id': member_id
            })
            request.session['message'] = 'Member updated successfully'
        except Exception as e:
            request.session['error'] = str(e)

        return redirect('admin_members')    

    member = execute_single("""
        SELECT * FROM vw_members WHERE member_id = :member_id
    """, {'member_id': member_id})
    if not member:
        request.session['error'] = 'Member not found'
        return redirect('admin_members')
    
    types = execute_query("SELECT type_id, type_name FROM membership_types ORDER BY type_id")

    return render(request, 'admin/member_edit.html', {
        'member': member,
        'types': types
    })


@admin_required
def admin_member_renew(request, member_id):
    [success] = call_procedure('sp_renew_membership',[member_id],[int])

    match success:
        case 1:
            request.session['message'] = 'MEMBERSHIP RENEWED FOR 12 MONTHS.'
        case 0:
            request.session['error'] = 'NO SUCH MEMBER FOUND'
        case -1:
            request.session['error'] = 'YOU HAVE PENDING FINES! PAY THEM TO RENEW YOUR MEMBERSHIP'
        case _:
            request.session['error'] = 'UNEXPECTED ERROR OCCURED DURING THE PROCESS'

    return redirect ('admin_members')                    

#book management
@admin_required
def admin_books(request):
    books = execute_query("""
        SELECT book_id, title, isbn13, publish_year,
               genre_name, publisher_name,
               total_copies, available_copies AS available,
               cover_page
        FROM vw_books ORDER BY book_id DESC
    """)

    message = request.session.pop('message',None)
    error = request.session.pop('error',None)

    return render(request, 'admin/books.html', {
        'books': books,
        'message': message,
        'error': error
    })


@admin_required
def admin_book_add(request):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        isbn13 = request.POST.get('isbn13', '').strip() or None
        subtitle = request.POST.get('subtitle', '').strip() or None
        genre_id = request.POST.get('genre_id')
        publisher_id = request.POST.get('publisher_id') or None
        publish_year = request.POST.get('publish_year') or None
        pages = request.POST.get('pages') or None
        description = request.POST.get('description', '').strip() or None
        cover_page = request.POST.get('cover_page', '').strip() or None

        try:
            execute_command("""
                INSERT INTO books (title, isbn13, subtitle, genre_id, publisher_id,
                                  publish_year, pages, description, cover_page)
                VALUES (:title, :isbn13, :subtitle, :genre_id, :publisher_id,
                        :publish_year, :pages, :description, :cover_page)
            """, {
                'title': title, 'isbn13': isbn13, 'subtitle': subtitle,
                'genre_id': genre_id, 'publisher_id': publisher_id,
                'publish_year': publish_year, 'pages': pages,
                'description': description, 'cover_page': cover_page
            })
            request.session['message'] = 'Book added successfully'
        except Exception as e:
            request.session['error'] = str(e)
        return redirect('admin_books')    

    genres = execute_query("SELECT genre_id, name FROM genres ORDER BY name")
    publishers = execute_query("SELECT publisher_id, name FROM publishers ORDER BY name")

    return render(request, 'admin/book_add.html', {
        'genres': genres,
        'publishers': publishers
    })


@admin_required
def admin_book_edit(request, book_id):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        isbn13 = request.POST.get('isbn13', '').strip() or None
        subtitle = request.POST.get('subtitle', '').strip() or None
        genre_id = request.POST.get('genre_id')
        publisher_id = request.POST.get('publisher_id') or None
        publish_year = request.POST.get('publish_year') or None
        pages = request.POST.get('pages') or None
        description = request.POST.get('description', '').strip() or None
        cover_page = request.POST.get('cover_page', '').strip() or None

        try:
            execute_command( """
                UPDATE books
                SET title = :title, isbn13 = :isbn13, subtitle = :subtitle,
                    genre_id = :genre_id, publisher_id = :publisher_id,
                    publish_year = :publish_year, pages = :pages, description = :description,
                    cover_page = :cover_page
                WHERE book_id = :book_id
            """, {
                'title': title, 'isbn13': isbn13, 'subtitle': subtitle,
                'genre_id': genre_id, 'publisher_id': publisher_id,
                'publish_year': publish_year, 'pages': pages,
                'description': description, 'cover_page': cover_page,
                'book_id': book_id
            })
            request.session['message'] = 'Book updated successfully'
        except Exception as e:
            request.session['error'] = str(e)

        return redirect('admin_books')    

    book = execute_single("SELECT * FROM books WHERE book_id = :book_id", {'book_id': book_id})
    if not book:
        request.session['error'] = 'Book not found'
        return redirect('admin_books')
    
    genres = execute_query("SELECT genre_id, name FROM genres ORDER BY name")
    publishers = execute_query("SELECT publisher_id, name FROM publishers ORDER BY name")

    return render(request, 'admin/book_edit.html', {
        'book': book, 'genres': genres, 'publishers': publishers
    })


@admin_required
def admin_book_copies(request, book_id):
    book = execute_single("SELECT book_id, title FROM books WHERE book_id = :book_id",
                         {'book_id': book_id})
    if not book:
        request.session['error'] = 'Book not found'
        return redirect('admin_books')
    
    copies = execute_query("""
        SELECT bc.copy_id, bc.status, bc.condition, bc.acquisition_date,
               s.code AS shelf_code, br.name AS branch_name
        FROM book_copies bc
        LEFT JOIN shelves s ON bc.shelf_id = s.shelf_id
        LEFT JOIN branches br ON s.branch_id = br.branch_id
        WHERE bc.book_id = :book_id
        ORDER BY bc.copy_id
    """, {'book_id': book_id})

    branches = execute_query("""
        SELECT b.branch_id, b.name, s.shelf_id, s.code
        FROM branches b
        JOIN shelves s ON b.branch_id = s.branch_id
        ORDER BY b.name, s.code
    """)

    message = request.session.pop('message',None)
    error = request.session.pop('error',None)

    return render(request, 'admin/book_copies.html', {
        'book': book, 'copies': copies, 'branches': branches,
        'message': message, 'error': error
    })


@admin_required
def admin_book_copy_add(request, book_id):
    if request.method == 'POST':
        shelf_id = request.POST.get('shelf_id')
        condition = request.POST.get('condition', 'NEW')

        try:
            execute_command("""
                INSERT INTO book_copies (book_id, shelf_id, acquisition_date, condition, status)
                VALUES (:book_id, :shelf_id, SYSDATE, :condition, 'AVAILABLE')
            """, {
                'book_id': book_id, 'shelf_id': shelf_id, 'condition': condition
            })
            request.session['message'] = 'Copy added successfully'
        except Exception as e:
            request.session['error'] = str(e)

    return redirect(f'/admin/books/{book_id}/copies/')

#borrowing management
@admin_required
def admin_borrowings(request):
    filter_type = request.GET.get('filter', 'active')
    where_clause = BORROWING_FILTERS.get(filter_type,BORROWING_FILTERS['active'])
    
    borrowings = execute_query(f"""
        SELECT issue_id, card_number, member_name AS full_name,
               book_title AS title, issue_date, due_date, return_date, status,
               cover_page
        FROM vw_borrowings
        WHERE {where_clause}
        ORDER BY issue_date DESC
        FETCH FIRST 100 ROWS ONLY
    """)

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'admin/borrowings.html', {
        'borrowings': borrowings,
        'filter': filter_type,
        'message': message,
        'error': error
    })


@admin_required
def admin_borrowing_return(request, issue_id):
    [success, fine_amount] = call_procedure(
        'sp_return_book',
        [int(issue_id)],
        [int, float]
    )

    match success:
        case 1:
            msg = 'Book returned successfully'
            if fine_amount and fine_amount > 0:
                msg += (
                    ' — Fine of Tk' + str(fine_amount) + ' generated'
                )
            request.session['message'] = msg
        case 0:
            request.session['error'] = 'Borrowing not found'
        case -1:
            request.session['error'] = 'Book already returned'
        case -2:
            request.session['error'] = "An error occured!!!"

    return redirect('admin_borrowings')
   

@admin_required
def admin_fines(request):
    filter_type = request.GET.get('filter', 'unpaid')

    where_clause = FINE_FILTERS.get(filter_type,FINE_FILTERS['unpaid'])

    fines = execute_query(f"""
        SELECT * FROM vw_fines
        WHERE {where_clause}
        ORDER BY calculated_at DESC
    """)

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'admin/fines.html', {
        'fines': fines,
        'filter': filter_type,
        'message': message,
        'error': error
    })

@admin_required
def admin_fine_settle(request, fine_id):
    fine = execute_single("""
           SELECT * from vw_fines
           WHERE fine_id = :fine_id
""",{'fine_id': fine_id})
    
    if not fine:
        request.session['error'] = "Fine record not found!!!"
        return redirect('admin_borrowings')
    
    if fine['SETTLED'] == 1:
        request.session['error'] = "This fine is already settled!!!"
        return redirect('admin_borrowings')
    
    if request.method == 'POST':
        amount = request.POST.get('amount')
        method = request.POST.get('method')
        note = request.POST.get('note', '')

        if not amount or not method:
            return render(request,'admin/fine_settle.html',{
                'fine':fine,
                'error': "Ensure required fields are filled!!!"
            })
        user_id = request.session.get('user_id')
        
        status = call_function(
            'fn_settle_fine',
            int,
            [fine['FINE_ID'],float(amount),method,user_id,note]
        )

        if status == 1:
            request.session['message'] = "Fine fully paid successfully..."
            return redirect('admin_borrowings')
        elif status == 2:
            due_amount = fine['AMOUNT_UNPAID']-float(amount)
            request.session['message'] = 'Payment recorded. Member still has a due of BDT ' +  str(due_amount)
            return redirect('admin_borrowings')
        elif status == -1:
            request.session['error'] = "This fine is already settled!!!"
            return redirect('admin_borrowings')
        elif status == 0:
            request.session['error'] = "Fine record not found!!!"
            return redirect('admin_borrowings')
        else:
            request.session['error'] = "An error occured!!!"
            return redirect('admin_borrowings')

    return render(request, 'librarian/fine_settle.html', {'fine': fine})

#branch management
@admin_required
def admin_branches(request):
    branches = execute_query("SELECT * FROM vw_branches ORDER BY name")

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'admin/branches.html', {
        'branches': branches,
        'message': message,
        'error': error
    })


@admin_required
def admin_branch_add(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        email = request.POST.get('email', '').strip()

        try:
            execute_command("""
                INSERT INTO branches (name, address, phone, email)
                VALUES (:name, :address, :phone, :email)
            """, {
                'name': name, 'address': address,
                'phone': phone, 'email': email
            })
            request.session['message'] = 'Branch added successfully'
        except Exception as e:
            request.session['error'] = str(e)

        return redirect('admin_branches')    

    return render(request, 'admin/branch_add.html')


@admin_required
def admin_branch_edit(request, branch_id):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        email = request.POST.get('email', '').strip()

        try:
            execute_command("""
                UPDATE branches SET name = :name, address = :address,
                       phone = :phone, email = :email
                WHERE branch_id = :branch_id
            """, {
                'name': name, 'address': address,
                'phone': phone, 'email': email,
                'branch_id': branch_id
            })
            request.session['message'] = 'Branch updated successfully'
            return redirect('admin_branches')
        except Exception as e:
            request.session['error'] = str(e)
            return redirect('admin_branches')

    branch = execute_single("SELECT * FROM branches WHERE branch_id = :branch_id", {'branch_id': branch_id})
    if not branch:
        request.session['error'] = 'Branch not found'
        return redirect('admin_branches')
    return render(request, 'admin/branch_edit.html', {'branch': branch})


#genre management
@admin_required
def admin_genres(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        try:
            execute_command("INSERT INTO genres (name) VALUES (:name)", {'name': name})
            request.session['message'] = 'Genre added successfully'
        except Exception as e:
            request.session['error'] = str(e)
        return redirect('admin_genres')    

    genres = execute_query("SELECT * FROM vw_genres ORDER BY name")

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'admin/genres.html', {
        'genres': genres,
        'message': message,
        'error': error
    })


#publishers management
@admin_required
def admin_publishers(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        website = request.POST.get('website', '').strip() or None
        email = request.POST.get('email', '').strip() or None
        try:
            execute_command("""
                INSERT INTO publishers (name, website, email)
                VALUES (:name, :website, :email)
            """, {'name': name, 'website': website, 'email': email})
            request.session['message'] = 'Publisher added successfully'
        except Exception as e:
            request.session['error'] = str(e)
        return redirect('admin_publishers')    

    publishers = execute_query("SELECT * FROM vw_publishers ORDER BY name")

    message = request.GET.get('message')
    error = request.GET.get('error')

    return render(request, 'admin/publishers.html', {
        'publishers': publishers,
        'message': message,
        'error': error
    })


#Author management
@admin_required
def admin_authors(request):
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip() or None
        try:
            execute_command("""
                INSERT INTO authors (full_name, email)
                VALUES (:full_name, :email)
            """, {'full_name': full_name, 'email': email})
            request.session['message'] = 'Author added successfully'
        except Exception as e:
            request.session['error'] = str(e)
        return redirect('admin_authors')    

    authors = execute_query("SELECT * FROM vw_authors ORDER BY full_name")

    message = request.GET.get('message')
    error = request.GET.get('error')

    return render(request, 'admin/authors.html', {
        'authors': authors,
        'message': message,
        'error': error
    })


#admin reports
@admin_required
def admin_reports(request):
    report_type = request.GET.get('type', 'overview')
    data = {}
    try:
        if report_type == 'overview':
            overview = execute_single("SELECT * FROM vw_report_overview")
            if overview:
                data['total_books'] = overview['TOTAL_BOOKS']
                data['total_copies'] = overview['TOTAL_COPIES']
                data['total_members'] = overview['TOTAL_MEMBERS']
                data['total_borrowings'] = overview['TOTAL_BORROWINGS']

        elif report_type == 'popular_books':
            data['books'] = execute_query("""
                SELECT
                    title,
                    COUNT(issue_id) AS borrow_count
                FROM vw_borrowings
                GROUP BY book_id, title
                ORDER BY borrow_count DESC
                FETCH FIRST 20 ROWS ONLY
            """)

        elif report_type == 'active_members':
            data['members'] = execute_query("""
                SELECT
                    full_name,
                    card_number,
                    COUNT(issue_id) AS borrow_count
                FROM vw_borrowings
                WHERE due_date > SYSDATE
                GROUP BY member_id, full_name, card_number
                ORDER BY borrow_count DESC
                FETCH FIRST 20 ROWS ONLY
            """)

        elif report_type == 'overdue':
            data['overdue'] = execute_query("""
                SELECT
                    member_name AS full_name,
                    card_number,
                    book_title AS title,
                    due_date,
                    days_overdue
                FROM vw_borrowings
                WHERE status = 'OVERDUE'
                ORDER BY days_overdue DESC
            """)

        elif report_type == 'fines':
            data['fines'] = execute_query("""
                SELECT
                    TO_CHAR(f.calculated_at, 'YYYY-MM') AS month,
                    COUNT(*) AS fine_count,
                    SUM(f.amount) AS total_amount,
                    SUM(
                        CASE WHEN f.settled = 1 THEN f.amount
                        ELSE 0 END
                    ) AS collected
                FROM fines f
                GROUP BY TO_CHAR(f.calculated_at, 'YYYY-MM')
                ORDER BY month DESC
                FETCH FIRST 12 ROWS ONLY
            """)
    except Exception as e:
        data['error'] = str(e)

    return render(request, 'admin/reports.html', {
        'report_type': report_type,
        'data': data
    })
# membership application management
@admin_required
def admin_applications(request):
    filter_type = request.GET.get('filter', 'pending')
    where_clause = APPLICATION_FILTERS.get(filter_type,APPLICATION_FILTERS['pending'])
    applications = execute_query(f"""
        SELECT application_id, status, applied_at, reviewed_at,
               phone, address, rejection_reason,
               user_id, full_name, email,
               type_name, membership_fee, reviewer_name
        FROM vw_applications
        WHERE {where_clause}
        ORDER BY applied_at DESC
    """)

    counts = execute_single("SELECT * FROM vw_application_counts")

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'admin/applications.html', {
        'applications': applications,
        'filter': filter_type,
        'counts': counts,
        'message': message,
        'error': error
    })


@admin_required
def admin_application_view(request, application_id):
    application = execute_single("""
        SELECT * FROM vw_applications WHERE application_id = :application_id
    """, {'application_id': application_id})

    if not application:
        request.session['error'] = 'Application not found'
        return redirect('admin_applications')

    return render(request, 'admin/application_view.html', {
        'application': application
    })


@admin_required
def admin_application_approve(request, application_id):
    admin_id = request.session.get('user_id')
    status = call_function('fn_approve_application', int,[application_id, admin_id])
    request.session['message'] = 'Application added successfully'
    if status > 0:
        request.session['message'] = "Application approved successfully....[Member ID: " + str(status) + "]"
        return redirect('admin_applications')
    
    match status:
        case 0:
            error = "Not found!!!"
        case -1:
            error = "User is already a member!!!!"
        case -2:
            error = "Application already processed!!!"
        case -5:
            error = "An error occured!!!"

    request.session['error'] = error
    return redirect('admin_applications')

@admin_required
def admin_application_reject(request, application_id):
    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()

        if not reason:
            request.session['error'] = 'Rejection reason is required'
            return redirect(f'/admin/applications/{application_id}/')

        
        admin_id = request.session.get('user_id')
        status  = call_procedure(
                'sp_reject_application',
                [application_id, admin_id, reason], []
            )
        if status == -1:
            request.session['error'] = 'Application already processed!!!'
            return redirect('admin_applications')
        elif status == 1:
            request.session['message'] = 'Application rejected'
            return redirect('admin_applications')
        elif status == 0:
            request.session['error'] = "Application not found"
            return redirect('admin_applications')
        else:
            request.session['error'] = "An error occured!!!"
            return redirect('admin_applications')
    application = execute_single("""
        SELECT application_id, full_name, type_name
        FROM vw_applications WHERE application_id = :application_id
    """, {'application_id': application_id})

    
    return render(request, 'admin/application_reject.html', {
        'application': application
    })


#Admin reservations
@admin_required
def admin_reservations(request):
    filter_type = request.GET.get('filter', 'active')
    where_clause = RESERVATION_FILTERS.get(filter_type,RESERVATION_FILTERS['active'])

    reservations = execute_query(f"""
        SELECT reservation_id, book_title, member_name, card_number,
               branch_name, reserve_date, status, available_copies, reserved_copies,
               cover_page
        FROM vw_reservations
        WHERE {where_clause}
        ORDER BY reserve_date DESC
        FETCH FIRST 200 ROWS ONLY
    """)

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'admin/reservations.html', {
        'reservations': reservations,
        'filter': filter_type,
        'message': message,
        'error': error,
    })


@admin_required
def admin_reservation_cancel(request, reservation_id):
    user_id = request.session.get('user_id')
    [success] = call_procedure(
        'sp_admin_cancel_reservation',
        [reservation_id, user_id],
        [int]
    )

    match success:
        case 0:
            request.session['error'] = "Reservation not found!!!"
            return redirect('admin_reservations')
        case -1:
            request.session['error'] = "Only active reservations can be cancelled"
            return redirect('admin_reservations')
        case -2:
            request.session['error'] = "You are not eligible to cancel the reservation!!!"
            return redirect('admin_reservations')
        case -7:
            request.session['error'] = "Unknown error occured!!!"
            return redirect('admin_reservations')


    request.session['message'] = "Reservation cancelled successfully"
    return redirect('admin_reservations')


@admin_required
def admin_reservation_accept(request, reservation_id):
    # find a librarian at the reservation's branch
    reservation = execute_single("""
        SELECT branch_id FROM reservations
        WHERE reservation_id = :reservation_id
    """, {'reservation_id': reservation_id})

    if not reservation:
        request.session['error'] = "Reservation not found!!!"
        return redirect('admin_reservations')

    branch_id = reservation.get('BRANCH_ID')
    if not branch_id:
        request.session['error'] = "Reservation isn't bound to a branch!!!"
        return redirect('admin_reservations')

    librarian = execute_single(f"""
        SELECT librarian_id FROM librarians
        WHERE employment_status = 'ACTIVE'
            AND branch_id = :branch_id
        FETCH FIRST 1 ROW ONLY
    """, {'branch_id': branch_id})

    if not librarian:
        request.session['error'] = "No active librarian found for this branch!!!"
        return redirect('admin_reservations')

    copy_id = call_function('fn_accept_reservation', int, [reservation_id, librarian['LIBRARIAN_ID']])

    match copy_id:
        case 0:
            request.session['error'] = "No available copy found at the branch!!!"
        case -1:
            request.session['error'] = "Reservation is not active!!!"
        case -5:
            request.session['error'] = "An error occured!!!"
        case _:
            request.session['message'] = "Reserved copy " + str(copy_id) + " for the member"

    return redirect('admin_reservations')


@admin_required
@transaction.atomic
def admin_reservation_fulfill(request, reservation_id):
    reservation = execute_single("""
        SELECT * FROM vw_reservations
        WHERE reservation_id = :reservation_id
    """, {'reservation_id': reservation_id})

    if not reservation:
        request.session['error'] = 'Reservation not found'
        return redirect('admin_reservations')

    if reservation['STATUS'] not in ('ACTIVE', 'ACCEPTED'):
        request.session['error'] = 'Reservation is not active'
        return redirect('admin_reservations')

    copy_status = 'RESERVED' if reservation['STATUS'] == 'ACCEPTED' else 'AVAILABLE'
    branch_condition = "AND br.branch_id = :branch_id" if reservation['BRANCH_ID'] else ""

    available_copies = execute_query(f"""
        SELECT
            bc.copy_id,
            bc.condition,
            bc.status,
            s.code AS shelf_code,
            br.name AS branch_name
        FROM book_copies bc
        LEFT JOIN shelves s ON bc.shelf_id = s.shelf_id
        LEFT JOIN branches br ON s.branch_id = br.branch_id
        WHERE bc.book_id = :book_id
            AND bc.status = :copy_status
            {branch_condition}
        ORDER BY br.name, s.code
    """, {'book_id': reservation['BOOK_ID'], 'copy_status': copy_status, 'branch_id':  reservation['BRANCH_ID']})

    if request.method == 'POST':
        copy_id = request.POST.get('copy_id')
        if not copy_id:
            return render(request, 'admin/reservation_fulfill.html', {
                'reservation': reservation,
                'available_copies': available_copies,
                'error': 'Please select a book copy',
            })

        librarian = execute_single("""
            SELECT l.librarian_id
            FROM librarians l
            JOIN shelves s ON s.branch_id = l.branch_id
            JOIN book_copies bc ON bc.shelf_id = s.shelf_id
            WHERE bc.copy_id = :copy_id AND l.employment_status = 'ACTIVE'
            FETCH FIRST 1 ROW ONLY
        """, {'copy_id': int(copy_id)})

        if not librarian:
            return render(request, 'admin/reservation_fulfill.html', {
                'reservation': reservation,
                'available_copies': available_copies,
                'error': 'No active librarian found for this branch',
            })

        loan_info = execute_single("""
            SELECT mt.loan_period_days
            FROM members m
            JOIN membership_types mt ON m.type_id = mt.type_id
            WHERE m.member_id = :member_id
        """, {'member_id': reservation['MEMBER_ID']})
        loan_days = loan_info['LOAN_PERIOD_DAYS'] if loan_info else 14

        [success] = call_procedure(
            'sp_issue_book_to_member',
            [reservation['MEMBER_ID'], copy_id, librarian['LIBRARIAN_ID'], loan_days],
            [int]
        )
        
        match success:
            case 1:
                request.session['message'] = 'Reservation fulfilled - book issued to member'
            case -1:
                request.session['error'] = 'NO SUCH DATA FOUND IN THE DATABASE'
            case -2:
                request.session['error'] = 'SOME ERROR OCCURED DURING THE PROCESS'    

        return redirect('admin_reservations')

    return render(request, 'admin/reservation_fulfill.html', {
        'reservation': reservation,
        'available_copies': available_copies,
    })



# notifications
@admin_required
def admin_notifications(request):
    user_id = request.session.get('user_id')
    error = request.session.pop('error', None)

    notifications = execute_query("""
        SELECT * FROM vw_notifications
        WHERE user_id = :user_id
    """, {'user_id': user_id})

    return render(request, 'admin/notifications.html', {
        'notifications': notifications,
        'error': error
    })


# Audit Logs
AUDIT_ACTION_FILTERS = {
    'all': '1=1',
    'register': "a.action = 'REGISTER'",
    'membership': "a.action IN ('CREATE_MEMBERSHIP', 'CANCEL_MEMBERSHIP', 'RENEW_MEMBERSHIP', 'APPROVE_APPLICATION', 'REJECT_APPLICATION')",
    'borrowing': "a.action IN ('RETURN_BOOK', 'ISSUE_BOOK')",
    'reservation': "a.action IN ('RESERVE_BOOK', 'ACCEPT_RESERVATION', 'CANCEL_RESERVATION', 'ADMIN_CANCEL_RESERVATION')",
    'fine': "a.action IN ('SETTLE_FINE')",
    'catalog': "a.action IN ('ADD_AUTHOR', 'ADD_BOOK')",
}

@admin_required
def admin_audit_logs(request):
    filter_type = request.GET.get('filter', 'all')
    where_clause = AUDIT_ACTION_FILTERS[filter_type]

    logs = execute_query(f"""
        SELECT a.audit_id, a.user_id, a.action, a.entity_type, a.entity_id,
               a.old_value, a.new_value, a.description, a.create_time,
               u.full_name AS user_name
        FROM audit_logs a
        LEFT JOIN users u ON a.user_id = u.user_id
        WHERE {where_clause}
        ORDER BY a.create_time DESC
        FETCH FIRST 200 ROWS ONLY
    """)

    return render(request, 'admin/audit_logs.html', {
        'logs': logs,
        'filter': filter_type,
    })
