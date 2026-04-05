from django.http import JsonResponse
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render, redirect
from .db_utils import *

def home(request):
    stats = {}
    try:
        stats = execute_single("SELECT * FROM vw_home_stats") or {}
    except Exception:
        pass

    recent_books = []
    try:
        recent_books = execute_query("""
            SELECT book_id, title, subtitle, publish_year,
                   publisher_name AS publisher,
                   genre_name AS genre,
                   authors, cover_page, isbn13
            FROM vw_books
            ORDER BY book_id DESC
            FETCH FIRST 6 ROWS ONLY
        """)
    except Exception:
        pass

    return render(request, 'home.html', {'stats': stats, 'recent_books': recent_books})


# def test_db(request):
#     sql = "SELECT 'Database connected!' AS message FROM DUAL"
#     result = execute_single(sql)
#     return JsonResponse(result)

# ------------------ helpers ---------------

def get_user(user_id):
    # get user info
    sql = """
        SELECT
            user_id,
            full_name,
            email,
            is_active,
            role_name,
            create_time
        FROM vw_users
        WHERE user_id = :user_id
    """
    user = execute_single(sql, {'user_id': user_id})
    
    return user

def get_application(user_id):
    sql = """
        SELECT
            application_id,
            status,
            applied_at,
            type_name,
            rejection_reason,
            reviewed_at
        FROM vw_applications
        WHERE user_id = :user_id
        ORDER BY application_id DESC
        FETCH FIRST 1 ROW ONLY
    """
    application = execute_single(sql, {'user_id': user_id})

    return application

def get_member(user_id):
    sql = """
        SELECT
            member_id,
            card_number,
            phone,
            type_name,
            activation_date,
            expiry_date,
            membership_status
        FROM vw_members
        WHERE user_id = :user_id
    """
    member = execute_single(sql, {'user_id': user_id})

    return member


def logout(request):
    request.session.flush()
    return redirect('login')

# ---------------- login ----------------------

def set_session(request, user):
    # store login sesssion
    request.session['user_id'] = user['USER_ID']
    request.session['user_name'] = user['FULL_NAME']
    request.session['user_email'] = user['EMAIL']
    request.session['user_role'] = user['ROLE_NAME']


def user_login(request):
    message = request.session.pop('message', None)
    if request.method == 'POST':
        # get id-pass user entered
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')

        user_id = call_function('fn_authenticate_user', int, [email, password])

        if user_id == 0:
            # user not found
            return render(request, 'login.html', {
                'error': "Invalid email or password"
            })
        
        elif user_id == -1:
            # deactivated
            return render(request, 'login.html', {
                'error': "Your account is inactive. Please contact admin..."
            })

        # success
        user = get_user(user_id)
        if user:
            set_session(request, user) #save current sessiohn
            return redirect('dashboard')
    
    return render(request, 'login.html', {'message': message})


def admin_login(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')

        user_id = call_function('fn_authenticate_user', int, [email, password])

        if user_id == 0:
            return render(request, 'admin_login.html', {
                'error': "Invalid admin credentials"
            })
        
        user = get_user(user_id)
        if user and user['ROLE_NAME'] == 'ADMIN':
            set_session(request, user)
            return redirect('dashboard')
        else:
            return render(request, 'admin_login.html', {
                'error': "You don't have access to Admin panel"
            })

    return render(request, 'admin_login.html')


# create new account
def register(request):
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not full_name or not email or not password:
            return render(request, 'register.html', {
                'error': "Ensure if all required fields are filled..."
            })

        if len(password) < 4:
            return render(request, 'register.html', {
                'error': "Password must have at least 4 letters"
            })

        if password != confirm_password:
            return render(request, 'register.html', {
                'error': "Passwords do not match..."
            })
        
        # using oracle func
        user_id = call_function(
            'fn_register_user',
            int,
            [full_name, email, password, 'NON-MEMBER']
        )

        if user_id == -1:
            return render(request, 'register.html', {
                'error': "Email already registered. Try login..."
            })
        
        elif user_id == -2:
            return render(request, 'register.html', {
                'error': "An error occured. Try again..."
            })

        request.session['message'] = 'Account created successfully! Please login.'
        return redirect('login')

    return render(request, 'register.html')


def dashboard(request):
    # user dashboard
    user_id = request.session.get('user_id')
    if not user_id:
        # direct to login page
        logout(request)

    user = get_user(user_id)
    if not user:
        logout(request)

    request.session['user_role'] = user['ROLE_NAME']

    member = None
    # membership info (if has any)
    if user['ROLE_NAME'] == 'MEMBER':
        member = get_member(user_id)

    application = None
    # application status
    if user['ROLE_NAME'] == 'NON-MEMBER':
        application = get_application(user_id)

    error = request.session.pop('error', None)

    return render(request, 'dashboard.html', {
        'user': user,
        'member_info': member,
        'pending_application': application,
        'error': error
    })



# ------------------ membership appliccation---------------

def apply_membership(request):
    # handle membership application
    user_id = request.session.get('user_id')

    if not user_id:
        # direct to login page
        logout(request)

    user_role = request.session.get('user_role')
    if user_role != 'NON-MEMBER':
        return redirect('dashboard')

    existing = get_application(user_id)
    rejected = None
    # cheking if an application already exist
    if existing:
        if existing['STATUS'] == 'APPROVED':
            return redirect('dashboard')
        elif existing['STATUS'] == 'PENDING':
            return render(request, 'application_status.html', {
                'application': existing,
                'status': 'PENDING'
            })
        else:
            rejected = existing

    # for displaying options
    membership_types = execute_query("""
        SELECT
            type_id,
            type_name,
            max_active_borrowings,
            loan_period_days,
            fine_per_day,
            grace_days,
            membership_fee,
            discount_rate
        FROM membership_types
        ORDER BY membership_fee
    """)

    if request.method == 'POST':
        type_id = request.POST.get('membership_type')
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()

        if not type_id or not phone or not address:
            return render(request, 'apply_membership.html', {
                'error': "Ensure if all required fields are filled...",
                'membership_types': membership_types,
                'rejected_app': rejected
            })

        if len(phone) != 11 or phone[:2] != '01':
            # phn no validity
            return render(request, 'apply_membership.html', {
                'error': "Enter a valid phone number...",
                'membership_types': membership_types,
                'rejected_app': rejected
            })

        if rejected:
            # reapplying -> update in the db
            execute_command("""
                UPDATE membership_applications
                SET
                    type_id = :type_id,
                    phone = :phone,
                    address = :address,
                    status = 'PENDING',
                    rejection_reason = NULL,
                    reviewed_by = NULL,
                    reviewed_at = NULL,
                    applied_at = SYSTIMESTAMP
                WHERE application_id = :application_id
            """, {
                'type_id': type_id,
                'phone': phone,
                'address': address,
                'application_id': existing['APPLICATION_ID']
            })

        else:
            # new application
            execute_command("""
                INSERT INTO membership_applications (user_id, type_id, phone, address, status)
                VALUES (:user_id, :type_id, :phone, :address, 'PENDING')
            """, {
                'user_id': user_id,
                'type_id': type_id,
                'phone': phone,
                'address': address
            })

        return render(request, 'application_status.html', {
            'success': True,
            'message': "Your membership application has been submitted successfully...",
            'status': 'PENDING'
        })

    return render(request, 'apply_membership.html', {
        'membership_types': membership_types,
        'rejected_app': rejected
    })


def application_status(request):
    # check membership application status
    user_id = request.session.get('user_id')
    if not user_id:
        # direct to login page
        logout(request)

    application = get_application(user_id)
    if not application:
        return redirect('apply_membership')

    return render(request, 'application_status.html', {
        'application': application,
        'status': application['STATUS']
    })



# ---------- display functions ---------------

def get_all_genres(request):
    sql = """
        SELECT
            genre_id,
            name
        FROM genres
        ORDER BY name
    """
    genres = execute_query(sql)

    return render(request, 'genres.html', {'genres': genres})


def get_all_books(request):
    user_id = request.session.get('user_id')
    if not user_id:
        logout(request)

    # search filterrs
    search_query = request.GET.get('q', '').strip()
    genre_filter = request.GET.get('genre', '')
    availability = request.GET.get('availability', '')
    sort_by = request.GET.get('sort', 'title')

    conditions = []
    params = {}

    # search bar
    if search_query:
        conditions.append("""
            (
                UPPER(title) LIKE UPPER(:q)
                OR UPPER(authors) LIKE UPPER(:q)
                OR UPPER(publisher_name) LIKE UPPER(:q)
                OR UPPER(isbn13) LIKE UPPER(:q)
            )
        """
        )
        params['q'] = f'%{search_query}%'

    if genre_filter:
        conditions.append("UPPER(genre_name) = UPPER(:genre)")
        params['genre'] = genre_filter

    if availability == 'available':
        conditions.append("available_copies > 0")
    elif availability == 'unavailable':
        conditions.append("available_copies = 0")

    where_clause = ''
    if conditions:
        where_clause = 'WHERE ' + ' AND '.join(conditions)

    match sort_by:
        case 'title':
            order_clause = 'title ASC'
        case 'year_desc':
            order_clause = 'publish_year DESC'
        case 'year_asc':
            order_clause = 'publish_year ASC'
        case 'copies':
            order_clause = 'available_copies DESC'

    sql = f"""
        SELECT
            book_id,
            title,
            isbn13,
            publish_year,
            genre_name,
            publisher_name,
            authors,
            available_copies,
            cover_page
        FROM vw_books
        {where_clause}
        ORDER BY {order_clause}
    """
    books = execute_query(sql, params)

    # fetch all genres for filter dropdown
    genres = execute_query("SELECT name FROM genres ORDER BY name")

    # check if user is a member(for reserve)
    user_role = request.session.get('user_role')
    is_member = (user_role == 'MEMBER')

    return render(request, 'books.html', {
        'books': books,
        'is_member': is_member,
        'genres': genres,
        'search_query': search_query,
        'genre_filter': genre_filter,
        'availability': availability,
        'sort_by': sort_by,
    })


def get_all_members(request):
    user_id = request.session.get('user_id')
    if not user_id:
        # direct to login page
        logout(request)
    
    sql = """
        SELECT
            member_id,
            card_number,
            full_name,
            type_name,
            membership_status
        FROM vw_members
        ORDER BY member_id
    """
    members = execute_query(sql)

    return render(request, 'members.html', {'members': members})


def get_all_branches(request):
    sql = """
        SELECT
            branch_id,
            name,
            address,
            phone,
            email
        FROM branches
        ORDER BY name
    """
    branches = execute_query(sql)

    return render(request, 'branches.html', {'branches': branches})


def get_all_authors(request):
    user_id = request.session.get('user_id')
    if not user_id:
        # direct to login page
        logout(request)
    
    
    sql = """
        SELECT
            author_id,
            full_name,
            email
        FROM authors
        ORDER BY full_name
    """
    authors = execute_query(sql)

    user_role = request.session.get('user_role', '')
    error = request.session.pop('error', None)
    return render(request, 'authors.html', {
        'authors': authors,
        'error': error,
        'user_role': user_role
    })


def add_author(request):
    user_id = request.session.get('user_id')
    user_role = request.session.get('user_role')

    if not user_id:
        # direct to login page
        logout(request)
    
    if user_role not in ('ADMIN', 'LIBRARIAN'):
        request.session['error'] = "You don't have permission to add an author"
        return redirect('authors')
    
    if request.method == 'POST':
        name = request.POST.get('full_name')
        email = request.POST.get('email') or None

        author_id = call_function(
            'fn_add_author',
            int,
            [name, email]
        )

        authors = execute_query("""
            SELECT
                author_id,
                full_name,
                email
            FROM authors
            ORDER BY full_name
        """)
        
        if author_id == -1:
            return render(request, 'add_author.html', {
            'authors': authors,
            'error': "Author already exists!!!"
        })

        elif author_id == 0:
            return render(request, 'add_author.html', {
            'authors': authors,
            'error': "An error occured!!!"
        })

        return render(request, 'authors.html', {
            'authors': authors,
            'message': 'Author added successfully'
        })

    return render(request, 'add_author.html')



# ---------- reservation system --------------

def reserve_book(request, book_id):
    user_id = request.session.get('user_id')

    if not user_id:
        # direct to login page
        logout(request)
    
    member_id = call_function('fn_get_member_id', int, [user_id])
    if not member_id:
        request.session['error'] = "You need to become a member to reserve a book"
        return redirect('dashboard')

    # get book info
    book = execute_single("""
        SELECT * FROM vw_books
        WHERE book_id = :book_id
    """, {'book_id': book_id})

    if not book:
        return redirect('books')

    # branches with avaailable books
    branches = execute_query("""
        SELECT
            branch_id,
            branch_name,
            available_copies
        FROM vw_book_branches
        WHERE book_id = :book_id
        ORDER BY branch_name
    """, {'book_id': book_id})

    if request.method == 'POST':
        branch_id = request.POST.get('branch_id') or None
        if branch_id:
            branch_id = int(branch_id)

        reservation_id = call_function(
            'fn_reserve_book',
            int,
            [book_id, member_id, branch_id]
        )

        if reservation_id > 0:
            message = "Book reserved successfully. Your Reservation ID: " + str(reservation_id)
            request.session['message'] = message
            return redirect('my_reservations')

        # errors
        match reservation_id:
            case 0:
                error = "Book is currently unavailable! Try again later..."
            case -1:
                error = "Check your membership status!!!"
            case -2:
                error = "You already have an active reservation for this book!!!"
            case -3:
                error = "You have reached your reservation limit!!!"
            case _:
                error = "Unknown error occured. Please try again..."

        request.session['error'] = error
        return redirect('dashboard')

    return render(request, 'reserve_book.html', {
        'book': book, 'branches': branches,
    })


def my_reservations(request):
    user_id = request.session.get('user_id')

    if not user_id:
        # direct to login page
        logout(request)
    
    member_id = call_function('fn_get_member_id', int, [user_id])
    if not member_id:
        request.session['error'] = "You need to become a member to reserve a book"
        return redirect('dashboard')

    reservations = execute_query("""
        SELECT
            reservation_id,
            book_title,
            branch_name,
            reserve_date,
            status,
            available_copies,
            cover_page
        FROM vw_reservations
        WHERE member_id = :member_id
        ORDER BY reserve_date DESC
    """, {'member_id': member_id})

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'my_reservations.html', {
        'reservations': reservations,
        'message': message,
        'error': error,
    })


def cancel_reservation(request, reservation_id):
    user_id = request.session.get('user_id')

    if not user_id:
        # direct to login page
        logout(request)
    
    member_id = call_function('fn_get_member_id', int, [user_id])
    if not member_id:
        request.session['error'] = "You need to become a member to access this page"
        return redirect('dashboard')

    [message] = call_procedure(
        'sp_cancel_reservation',
        [reservation_id, member_id],
        [str]
    )

    if message == 'success':
        request.session['message'] = "Your reservation has been cancelled successfully..."
        return redirect('my_reservations')
    
    request.session['message'] = message
    return redirect('my_reservations')


def my_borrowings(request):
    user_id = request.session.get('user_id')

    if not user_id:
        # direct to login page
        logout(request)
    
    member_id = call_function('fn_get_member_id', int, [user_id])
    if not member_id:
        request.session['error'] = "You need to become a member to access this page"
        return redirect('dashboard')

    # summary
    summary = execute_single("""
        SELECT * FROM vw_member_borrowings
        WHERE member_id = :member_id
    """, {'member_id': member_id})


    all_borrowings = execute_query("""
        SELECT
            issue_id,
            book_title,
            issue_date,
            due_date,
            return_date,
            status,
            days_overdue,
            cover_page
        FROM vw_borrowings
        WHERE member_id = :member_id
        ORDER BY issue_date DESC
    """, {'member_id': member_id})

    # filter  options
    filter = request.GET.get('filter', 'all')
    match filter:
        case 'active':
            borrowings = [
                b for b in all_borrowings 
                    if b['RETURN_DATE'] is None and b['STATUS'] != 'OVERDUE'
            ]
        case 'overdue':
            borrowings = [
                b for b in all_borrowings
                    if b['STATUS'] == 'OVERDUE'
            ]
        case 'returned':
            borrowings = [
                b for b in all_borrowings
                    if b['RETURN_DATE']
            ]
        case _:
            borrowings = all_borrowings

    # unpaid fines
    fines = execute_query("""
        SELECT
            fine_id,
            book_title,
            amount,
            overdue_days,
            settled
        FROM vw_fines
        WHERE member_id = :member_id AND settled = 0
        ORDER BY calculated_at DESC
    """, {'member_id': member_id})

    return render(request, 'my_borrowings.html', {
        'borrowings': borrowings,
        'summary': summary,
        'fines': fines,
        'filter': filter 
    })


# ------------ notifications ----------------
def user_notifications(request):
    user_id = request.session.get('user_id')
    if not user_id:
        # direct to login page
        logout(request)

    user = get_user(user_id)
    if not user:
        logout(request)

    error = request.session.pop('error', None)

    notifications = execute_query("""
        SELECT
            notification_id,
            user_id,
            full_name,
            type,
            subject,
            description,
            sent_time,
            read_status
        FROM vw_notifications
        WHERE user_id = :user_id
    """, {'user_id': user_id})


    return render(request, 'user_notifications.html', {
        'notifications': notifications,
        'error': error
    })


def member_notifications(request):
    user_id = request.session.get('user_id')
    if not user_id:
        # direct to login page
        logout(request)

    member_id = call_function('fn_get_member_id', int, [user_id])
    if not member_id:
        return redirect('user_notifications')

    error = request.session.pop('error', None)

    notifications = execute_query("""
        SELECT
            notification_id,
            type,
            user_id,
            full_name,
            card_number,
            expiry_date,
            subject,
            description,
            sent_time,
            read_status
        FROM vw_notifications
        WHERE user_id = :user_id
    """, {'user_id': user_id})


    return render(request, 'user_notifications.html', {
        'notifications': notifications,
        'error': error
    })

