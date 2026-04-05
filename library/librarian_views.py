from django.http import JsonResponse
from django.shortcuts import render, redirect
from .db_utils import *
from functools import wraps

# ------------- helpers ---------------
def get_user(user_id):
    sql = """
        SELECT
            user_id,
            full_name,
            email,
            role_name,
            is_active
        FROM vw_users
        WHERE user_id = :user_id
    """
    return execute_single(sql, {'user_id': user_id})


def get_librarian(user_id):
    sql = """
        SELECT
            l.librarian_id,
            l.branch_id,
            b.name AS branch_name
        FROM librarians l
        JOIN branches b ON l.branch_id = b.branch_id
        WHERE l.user_id = :user_id
            AND l.employment_status = 'ACTIVE'
    """
    librarian = execute_single(sql, {'user_id': user_id})
    return librarian


def librarian_required(view_func):
    """Decorator: only LIBRARIAN or ADMIN can access"""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user_id = request.session.get('user_id')

        if not user_id:
            request.session.flush()
            return redirect('login')

        user = get_user(user_id)
        if not user:
            request.session.flush()
            return redirect('login')

        user_role = user['ROLE_NAME']
        request.session['user_role'] = user_role

        if user_role not in ('LIBRARIAN', 'ADMIN'):
            return render(request, 'librarian/access_denied.html')

        return view_func(request, *args, **kwargs)
    return wrapper


# librarian dashboaard
@librarian_required
def librarian_dashboard(request):
    stats = execute_single("SELECT * FROM vw_librarian_dashboard_stats")

    borrowings = execute_query("""
        SELECT
            issue_id,
            member_name,
            book_title,
            issue_date,
            status
        FROM vw_borrowings
        WHERE return_date IS NULL
        ORDER BY issue_date DESC
        FETCH FIRST 10 ROWS ONLY
    """)

    reservations = execute_query("""
        SELECT
            reservation_id,
            book_title,
            member_name,
            reserve_date,
            available_copies
        FROM vw_reservations
        WHERE status = 'ACTIVE'
        ORDER BY reserve_date
        FETCH FIRST 10 ROWS ONLY
    """)

    return render(request, 'librarian/dashboard.html', {
        'stats': stats,
        'recent_borrowings': borrowings,
        'pending_reservations': reservations
    })


# create user on behallf of an user
@librarian_required
def librarian_create_user(request):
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
        name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()
        confirm_password = request.POST.get('confirm_password', '')
        type_id = request.POST.get('type_id')
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()

        form_data = {
            'full_name': name,
            'email': email,
            'phone': phone,
            'address': address
        }

        # validation
        if not name or not email or not password or not type_id or not phone or not address:
            return render(request, 'librarian/create_user.html', {
                'error': "Ensure if all required fields are filled...",
                'membership_types': membership_types,
                'form_data': form_data
            })

        if len(password) < 4:
            return render(request, 'librarian/create_user.html', {
                'error': "Password must be at least 4 characters",
                'membership_types': membership_types,
                'form_data': form_data
            })
        
        if password != confirm_password:
            return render(request, 'librarian/create_user.html', {
                'error': "Passwords do not match...",
                'membership_types': membership_types,
                'form_data': form_data
            })

        if len(phone) != 11 or phone[:2] != '01':
            # phn no validity
            return render(request, 'librarian/create_user.html', {
                'error': "Enter a valid phone number...",
                'membership_types': membership_types,
                'form_data': form_data
            })
        
        librarian_uid = request.session.get('user_id')
        [new_user_id, new_member_id] = call_procedure(
            'sp_librarian_create_user',
            [name, email, password, int(type_id), phone, address, librarian_uid],
            [int, int]
        )

        if new_member_id == -1:
            return render(request, 'librarian/create_user.html', {
                'error': "Member already registered",
                'membership_types': membership_types,
                'form_data': form_data
            })

        request.session['message'] = "User (ID: " + str(new_user_id) + ") and member account (ID: " + str(new_member_id) + ") has been created successfully"
        return redirect('librarian_members')

    return render(request, 'librarian/create_user.html', {
        'membership_types': membership_types
    })


# --------------- application management------------
@librarian_required
def librarian_applications(request):
    # all membership application
    all_applications = execute_query("""
        SELECT * FROM vw_applications
        ORDER BY applied_at DESC
    """)

    filter = request.GET.get('filter', 'pending')

    # filtering applications
    match filter:
        case 'all':
            applications = all_applications
        case 'approved':
            applications = [
                a for a in all_applications
                    if a['STATUS'] == 'APPROVED'
            ]
        case 'rejected':
            applications = [
                a for a in all_applications
                    if a['STATUS'] == 'REJECTED'
            ]
        case _:
            applications = [
                a for a in all_applications
                    if a['STATUS'] == 'PENDING'
            ]

    counts = execute_single("SELECT * FROM vw_application_counts")

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'librarian/applications.html', {
        'applications': applications,
        'filter': filter,
        'counts': counts,
        'message': message,
        'error': error,
    })


@librarian_required
def librarian_application_view(request, application_id):
    application = execute_single("""
        SELECT * FROM vw_applications
        WHERE application_id = :application_id
    """, {'application_id': application_id})

    request.session['error'] = "Application not found!!!"
    if not application:
        return redirect('librarian_applications')

    return render(request, 'librarian/application_view.html', {
        'application': application
    })


@librarian_required
def librarian_application_approve(request, application_id):
    # approve an application
    user_id = request.session.get('user_id')
    member_id = call_function('fn_approve_application', 
        int,
        [application_id, user_id])
    
    if member_id > 0:
        request.session['message'] = "Application approved successfully... [Member ID: " + str(member_id) + "]"
        return redirect('librarian_applications')

    match member_id:
        case 0:
            error = "Not found!!!"
        case -1:
            error = "User is already a member!!!"
        case -2:
            error = "Application already processed!!!"

    request.session['error'] = error
    return redirect('librarian_applications')


@librarian_required
def librarian_application_reject(request, application_id):
    # reject application
    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()
        if not reason:
            request.session['error'] = "Rejection reason is required!!!"
            return redirect('librarian_applications')

        user_id = request.session.get('user_id')
        [success] = call_procedure(
            'sp_reject_application',
            [application_id, user_id, reason],
            [int]
        )

        if success == 1:
            request.session['message'] = "Application rejected..."
        elif success == 0:
            request.session['error'] = "Application not found!!!"
        elif success == -1:
            request.session['error'] = "Application already processed!!!"
        else:
            request.session['error'] = "An error occured!!!"

        return redirect('librarian_applications')

    application = execute_single("""
        SELECT * FROM vw_applications
        WHERE application_id = :application_id
    """, {'application_id': application_id})

    if not application:
        request.session['error'] = "Application not found!!!"
        return redirect('librarian_applications')

    return render(request, 'librarian/application_reject.html', {
        'application': application
    })


# --------- membership management --------------------------
@librarian_required
def librarian_members(request):
    members = execute_query("""
        SELECT * FROM vw_members
        ORDER BY member_id
    """)

    error = request.session.pop('error', None)
    message = request.session.pop('message', None)

    return render(request, 'librarian/members.html', {
        'members': members,
        'message': message,
        'error': error
    })


@librarian_required
def librarian_member_renew(request, member_id):
    # renew membership by 1 yr
    [success] = call_procedure('sp_renew_membership', [member_id], [int])
    if success == 0:
        request.session['error'] = "Member not found!!!"
    elif success == -1:
        request.session['error'] = "Member has too much fines unpaid! Please pay first..."
    elif success == 1:
        request.session['message'] = "Membership renewed for 12 months"
    else:
        request.session['error'] = "SOME ERROR OCCURED DURING THE PROCESS!"
    
    return redirect('librarian_members')


@librarian_required
def librarian_member_cancel(request, member_id):
    #show confirmation page
    member = execute_single("""
        SELECT * FROM vw_members 
        WHERE member_id = :member_id
    """, {'member_id': member_id})

    if not member:
        request.session['error'] = "Member not found!!!"
        return redirect('librarian_members')

    active_borrowings = execute_single("""
        SELECT active_count 
        FROM vw_member_borrowings
        WHERE member_id = :member_id
    """, {'member_id': member_id})

    # cancel membership
    if request.method == 'POST':
        user_id = request.session.get('user_id')
        success = call_function('fn_cancel_membership', int, [member_id, user_id])

        match success:
            case 1:
                request.session['message'] = "Membership revoked successfully..."
            case 0:
                request.session['error'] = "Member not found!!!"
            case -1:
                request.session['error'] = "Cannot cancel membership!!! member has unreturned books"
            case _:
                request.session['error'] = "An error occured!!!"
    
        return redirect('librarian_members')

    return render(request, 'librarian/member_cancel.html', {
        'member': member,
        'active_borrowings': active_borrowings
    })


# --------------- borrowings and reservations --------------------
#-----HELPER FUNCTION-------------
BORROWING_FILTERS = {
    'all' : "1=1",
    'overdue': "status = 'OVERDUE'",
    'returned' : "return_date IS NOT NULL",
    'active': "return_date is NULL"
}

RESERVATION_FILTERS = {
    'all': "1=1",
    'fulfilled': "status = 'FULFILLED'",
    'cancelled': "status IN ('CANCELLED', 'EXPIRED')",
    'active': "status IN ('ACTIVE', 'ACCEPTED')"
}

#Borrowings
@librarian_required
def librarian_borrowings(request):
    #list of borrowings
    filter = request.GET.get('filter', 'active') #It gets filter type

    condition = BORROWING_FILTERS.get(filter,BORROWING_FILTERS['active'])
        
    user_id = request.session.get('user_id')
    lib_user = get_librarian(user_id)

    if not lib_user:
         return render(request, 'librarian/borrowings.html',{
             'borrowings': [],
             'filter':filter,
             'message' : None,
             'error' : 'You are not assigned to any branch',
             'can_issue' : False,
             'branch_name' : None,
         })

    branch_id = lib_user['BRANCH_ID']
    borrowings = execute_query(f"""
            SELECT vb.issue_id, 
                    vb.card_number,
                    vb.member_name,
                    vb.book_title,
                    vb.issue_date, 
                    vb.due_date,
                    vb.return_date, 
                    vb.status, 
                    vb.days_overdue
            FROM vw_borrowings vb
            JOIN book_copies bc 
            ON vb.copy_id = bc.copy_id
            LEFT JOIN shelves s 
            ON bc.shelf_id = s.shelf_id
            WHERE {condition} AND s.branch_id = :branch_id 
            ORDER BY vb.issue_date DESC
            FETCH FIRST 100 ROWS ONLY
        """, {'branch_id': int(branch_id)}) #branch id given as input to get info
    
    message = request.GET.get('message')
    error = request.GET.get('error')

    return render(request, 'librarian/borrowings.html', {
        'borrowings': borrowings,
        'filter': filter,
        'message': message,
        'error': error,
        'can_issue': True,
        'branch_name': lib_user['BRANCH_NAME'],
    })


#Reservations
@librarian_required
def librarian_reservations(request):
    #helps getting reservations
    filter = request.GET.get('filter', 'active')

    condition = RESERVATION_FILTERS.get(filter,RESERVATION_FILTERS['active'])

    user_id = request.session.get('user_id')

    lib_user = get_librarian(user_id) #gets librarian id as dictionary

    if not lib_user:
         return render(request,'librarian/reservations.html',{
             'reservations' : [],
             'filter' : filter,
             'message' : None,
             'error' : 'You are not assigned to any branch.',
             'branch_name' : None,
         })
    branch_id = lib_user['BRANCH_ID']
    reservations = execute_query(f"""
            SELECT reservation_id, book_title, member_name, card_number,
                   branch_name, reserve_date, status, available_copies, reserved_copies
            FROM vw_reservations
            WHERE {condition}
              AND (branch_id = :branch_id OR branch_id IS NULL)
            ORDER BY reserve_date DESC
            FETCH FIRST 100 ROWS ONLY
        """, {'branch_id': int(branch_id)})

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'librarian/reservations.html', {
        'reservations': reservations,
        'filter': filter,
        'message': message,
        'error': error,
        'branch_name': lib_user['BRANCH_NAME'],
    })

# accept a reservation
@librarian_required
def librarian_accept_reservation(request, reservation_id):
    user_id = request.session.get('user_id')
    lib_user = get_librarian(user_id)
    if not lib_user:
        return render(request, 'librarian/access_denied.html')

    copy_id = call_function('fn_accept_reservation', int, [reservation_id, lib_user['LIBRARIAN_ID']])

    match copy_id:
        case 0:
            request.session['error'] = "No available copy found in your branch!!!"
        case -1:
            request.session['error'] = "Reservation is not active!!!"
        case -5:
            request.session['error'] = "An error occured!!!"
        case _:
            request.session['message'] = "Reserved copy " + str(copy_id) + " for the member"

    return redirect('librarian_reservations')


@librarian_required
def librarian_cancel_reservation(request, reservation_id):
    user_id = request.session.get('user_id')
    [success] = call_procedure(
        'sp_admin_cancel_reservation',
        [reservation_id, user_id],
        [int]
    )

    match success:
        case 0:
            request.session['error'] = "Reservation not found!!!"
        case -1:
            request.session['error'] = "Only active reservations can be cancelled"
        case -2:
            request.session['error'] = "You are not eligible to cancel this reservation!!!"
        case -7:
            request.session['error'] = "Unknown error occured!!!"
        case 1:
            request.session['message'] = "Reservation cancelled successfully"

    return redirect('librarian_reservations')


@librarian_required
def librarian_fulfill_reservation(request, reservation_id):
    user_id = request.session.get('user_id')
    lib_user = get_librarian(user_id)

    if not lib_user:
        return render(request,'librarian/access_denied.html',{
            'error':'You are not assigned to any branch'
        })
    
    # Get reservation details
    reservation = execute_single("""
        SELECT
            reservation_id,
            book_id,
            cover_page,
            member_id,
            member_name,
            branch_id,
            status,
            book_title,
            card_number
        FROM vw_reservations
        WHERE reservation_id = :reservation_id
    """, {'reservation_id': reservation_id})

    # validation
    if not reservation:
        request.session['error'] = 'Reservation not found'
        return redirect('librarian_reservations')

    if reservation['STATUS'] not in ('ACTIVE', 'ACCEPTED'):
        request.session['error'] = 'Reservation is not active'
        return redirect('librarian_reservations')

    lib_branch_id = lib_user['BRANCH_ID']

    if reservation['BRANCH_ID'] and reservation['BRANCH_ID'] != lib_branch_id:
        request.session['error'] = 'This reservation belongs to another branch'
        return redirect('librarian_reservations')

    copy_status = 'RESERVED' if reservation['STATUS'] == 'ACCEPTED' else 'AVAILABLE'
    available_copies = execute_query("""
        SELECT bc.copy_id, bc.condition, bc.status,
            s.code AS shelf_code, br.name AS branch_name
        FROM book_copies bc
        LEFT JOIN shelves s ON bc.shelf_id = s.shelf_id
        LEFT JOIN branches br ON s.branch_id = br.branch_id
        WHERE bc.book_id = :book_id
        AND bc.status = :copy_status
        AND s.branch_id = :branch_id
        ORDER BY br.name, s.code
    """, {'book_id': int(reservation['BOOK_ID']), 'branch_id': int(lib_branch_id), 'copy_status': copy_status})

    if request.method == 'POST':
        copy_id = request.POST.get('copy_id')
        if not copy_id:
            return render(request, 'librarian/fulfill_reservation.html', {
                'reservation': reservation,
                'available_copies': available_copies,
                'error': 'Please select a book copy',
            })
        
        try:
            librarian_id = lib_user['LIBRARIAN_ID']
            #Look for required Copy of the book
            copy_found = execute_single("""  
                SELECT bc.copy_id
                FROM book_copies bc
                JOIN shelves s ON bc.shelf_id = s.shelf_id
                WHERE bc.copy_id = :copy_id
                  AND bc.book_id = :book_id
                  AND bc.status = :copy_status
                  AND s.branch_id = :branch_id
            """, {
                'copy_id': int(copy_id),
                'book_id': int(reservation['BOOK_ID']),
                'branch_id': int(lib_branch_id),
                'copy_status': copy_status,
            })

            if not copy_found:
                return render(request, 'librarian/fulfill_reservation.html', {
                    'reservation': reservation,
                    'available_copies': available_copies,
                    'error': 'Selected copy is not available at your branch',
                })
            
            loan_info = execute_single("""
                SELECT mt.loan_period_days
                FROM members m
                JOIN membership_types mt ON m.type_id = mt.type_id
                WHERE m.member_id = :member_id
            """, {'member_id': int(reservation['MEMBER_ID'])})

            loan_days = loan_info['LOAN_PERIOD_DAYS'] if loan_info else 14

            [success] = call_procedure(
                'sp_issue_book_to_member',
                [reservation['MEMBER_ID'], copy_id, librarian_id, loan_days],
                [int]
            )

            match success:
                case 1:
                    request.session['message'] = 'Reservation fulfilled - book issued to member' 
                case -1:
                    request.session['error'] = 'NO DATA EXISTS IN THE DATABASE'
                case -2:
                    request.session['error'] = 'SOME ERROR OCCURED DURING THE PROCESS!!!!!'    
            # The trigger trg_fulfill_reservation_on_borrow will auto-fulfill the reservation
            return redirect('librarian_reservations')    

        except Exception as e:
            return render(request, 'librarian/fulfill_reservation.html', {
                'reservation': reservation,
                'available_copies': available_copies,
                'error': f'Error fulfilling reservation: {str(e)}',
            })

    return render(request, 'librarian/fulfill_reservation.html', {
        'reservation': reservation,
        'available_copies': available_copies,
    })


#ISSUE BOOK WITHOUT RESERVATION
@librarian_required
def librarian_issue_book(request):
    # get library and his/her branch
    user_id = request.session.get('user_id')
    lib_user = get_librarian(user_id)
    selected_book_id = request.GET.get('book_id') or request.POST.get('book_id')

    if not lib_user:
        request.session['error'] = 'You are not assigned to any branch'
        return redirect('librarian_borrowings')

    lib_branch_id = lib_user['BRANCH_ID']
    # members
    members = execute_query("""
        SELECT
            member_id,
            card_number, 
            full_name,
            type_name,
            max_active_borrowings,
            loan_period_days,
            membership_status, 
            expiry_date
        FROM vw_members
        WHERE membership_status = 1 AND expiry_date > SYSDATE
        ORDER BY full_name
    """)

    # Only show books that have available copies at librarian's branch
    books = execute_query("""
        SELECT b.book_id, b.title, b.isbn13,
               COUNT(bc.copy_id) AS available_copies
        FROM books b
        JOIN book_copies bc ON bc.book_id = b.book_id
        JOIN shelves s ON bc.shelf_id = s.shelf_id
        WHERE bc.status = 'AVAILABLE' AND s.branch_id = :branch_id
        GROUP BY b.book_id, b.title, b.isbn13
        ORDER BY b.title
    """, {'branch_id': int(lib_branch_id)})

    available_copies = []
    if selected_book_id:
        available_copies = execute_query("""
            SELECT bc.copy_id, bc.condition, bc.status,
                   s.code AS shelf_code, br.name AS branch_name
            FROM book_copies bc
            LEFT JOIN shelves s ON bc.shelf_id = s.shelf_id
            LEFT JOIN branches br ON s.branch_id = br.branch_id
            WHERE bc.book_id = :book_id AND bc.status = 'AVAILABLE'
              AND s.branch_id = :branch_id
            ORDER BY s.code
        """, {'book_id': int(selected_book_id), 'branch_id': int(lib_branch_id)})

    if request.method == 'POST':
        member_id = request.POST.get('member_id')
        copy_id = request.POST.get('copy_id')

        if not all([member_id,copy_id,selected_book_id]):
            return render(request, 'librarian/issue_book.html', {
                'members': members, 'books': books,
                'available_copies': available_copies,
                'selected_book_id': selected_book_id,
                'selected_member_id': member_id,
                'error': 'Please select a member, a book, and a copy',
            })
        try:
            librarian_id = lib_user['LIBRARIAN_ID']

            copy_found = execute_single("""
                SELECT bc.copy_id
                FROM book_copies bc
                JOIN shelves s ON bc.shelf_id = s.shelf_id
                WHERE bc.copy_id = :copy_id
                    AND bc.book_id = :book_id
                    AND bc.status = 'AVAILABLE'
                    AND s.branch_id = :branch_id
            """, {
                'copy_id': int(copy_id),
                'book_id': int(selected_book_id),
                'branch_id': int(lib_branch_id),
            })
            if not copy_found:
                return render(request, 'librarian/issue_book.html', {
                    'members': members, 'books': books,
                    'available_copies': available_copies,
                    'selected_book_id': selected_book_id,
                    'selected_member_id': member_id,
                    'error': 'Selected copy is not available at your branch',
                })
            
            # Check active borrowing count
            active_count = call_function('fn_active_borrowing_count', int, [int(member_id)])

            member_info = execute_single("""
                SELECT max_active_borrowings, loan_period_days
                FROM vw_members
                WHERE m.member_id = :member_id
            """, {'member_id': int(member_id)})

            if member_info and active_count >= member_info['MAX_ACTIVE_BORROWINGS']:
                return render(request, 'librarian/issue_book.html', {
                    'members': members, 'books': books,
                    'available_copies': available_copies,
                    'selected_book_id': selected_book_id,
                    'selected_member_id': member_id,
                    'error': f'Member has reached borrowing limit ({member_info["MAX_ACTIVE_BORROWINGS"]})',
                })
            loan_days = member_info['LOAN_PERIOD_DAYS'] if member_info else 14

            success = call_procedure('sp_issue_book_to_member',[member_id,copy_id,librarian_id,loan_days],[int])
            match success:
                case 1:
                    request.session['message'] = 'Book issued successfully'
                case -1:
                    request.session['error'] = 'NO SUCH DATA FOUND IN THE DATABASE'
                case -2:
                    request.session['error'] = 'SOME ERROR OCCURRED DURING THE PROCESS'
            return redirect('librarian_borrowings')               

        except Exception as e:
            return render(request, 'librarian/issue_book.html', {
                'members': members, 'books': books,
                'available_copies': available_copies,
                'selected_book_id': selected_book_id,
                'selected_member_id': member_id,
                'error': f'Error issuing book: {str(e)}',
            })
    return render(request, 'librarian/issue_book.html', {
        'members': members,
        'books': books,
        'available_copies': available_copies,
        'selected_book_id': selected_book_id,
    })



#RETURN BOOK
@librarian_required
def librarian_return_book(request, issue_id):
    user_id = request.session.get('user_id')

    [success, fine_amount] = call_procedure(
        'sp_return_book',
        [int(issue_id)],
        [int, float]
    )

    match success:
        case 0:
            request.session['error'] = "Borrowing not found!!!"
            return redirect('librarian_borrowings')
        case -1:
            request.session['error'] = "Book already returned!!!"
            return redirect('librarian_borrowings')
        case -2:
            request.session['error'] = "An error occured!!!"
            return redirect('librarian_borrowings')
        case 1:
            if fine_amount and fine_amount > 0:
                request.session['message'] = 'Book returned. Fine of BDT ' + str(fine_amount) + ' generated'

                fine_record = execute_single("""
                    SELECT fine_id FROM fines
                    WHERE issue_id = :issue_id
                """, {'issue_id': issue_id})

                return redirect('librarian_fine_settle', fine_id = fine_record['FINE_ID'])

            else:
                request.session['message'] = "Book returned successfully"
    
    return redirect('librarian_borrowings')


@librarian_required
def librarian_fines(request):
    filter_type = request.GET.get('filter', 'unpaid')
    
    if filter_type == 'paid':
        condition = "SETTLED = 1"
    elif filter_type == 'all':
        condition = "1=1"
    else:
        condition = "SETTLED = 0"

    fines = execute_query(f"""
        SELECT * FROM vw_fines
        WHERE {condition}
        ORDER BY CALCULATED_AT DESC
    """)

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'librarian/fines.html', {
        'fines': fines,
        'filter': filter_type,
        'message': message,
        'error': error
    })


@librarian_required
def librarian_fine_settle(request, fine_id):
    fine = execute_single("""
        SELECT * from vw_fines
        WHERE fine_id = :fine_id
    """, {'fine_id': fine_id})

    if not fine:
        request.session['error'] = "Fine record not found!!!"
        return redirect('librarian_borrowings')

    if fine['SETTLED'] == 1:
        request.session['error'] = "This fine is already settled!!!"
        return redirect('librarian_borrowings')

    if request.method == 'POST':
        amount = request.POST.get('amount')
        method = request.POST.get('method')
        note = request.POST.get('note', '')

        if not amount or not method:
            return render(request, 'librarian/fine_settle.html', {
                'fine': fine,
                'error': "Ensure required fields are filled!!!"
            })

        user_id = request.session.get('user_id')
        lib_user = get_librarian(user_id)
        
        status = call_function(
            'fn_settle_fine', 
            int, 
            [fine['FINE_ID'], float(amount), method, lib_user['LIBRARIAN_ID'], note]
        )

        if status == 1:
            request.session['message'] = "Fine fully paid successfully..."
            return redirect('librarian_borrowings')
        elif status == 2:
            due_amount = fine['AMOUNT_UNPAID'] - float(amount)
            request.session['message'] = 'Payment recorded. Member still has a due of BDT ' +  str(due_amount)
            return redirect('librarian_borrowings')
        elif status == -1:
            request.session['error'] = "This fine is already settled!!!"
            return redirect('librarian_borrowings')
        elif status == -2:
            request.session['error'] = "An error occured!!!"
            return redirect('librarian_borrowings')
        else:
            request.session['error'] = "Fine record not found!!!"
            return redirect('librarian_borrowings')

    return render(request, 'librarian/fine_settle.html', {'fine': fine})



# ------------ books and copies management----------

@librarian_required
def librarian_books(request):
    # list books
    user_id = request.session.get('user_id')
    librarian = get_librarian(user_id)
    if not librarian:
        return render(request, 'librarian/access_denied.html')

    branch_id = librarian['BRANCH_ID']
    branch_name = librarian['BRANCH_NAME']
    filter = request.GET.get('filter', 'branch')

    if filter == 'all':
        books = execute_query("""
            SELECT * FROM vw_books
            ORDER BY title
        """)
    else:
        books = execute_query("""
            SELECT * FROM vw_book_branches
            WHERE branch_id = :branch_id
            ORDER BY title
        """, {'branch_id': branch_id})

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'librarian/books.html', {
        'books': books,
        'branch_name': branch_name,
        'filter': filter,
        'message': message,
        'error': error,
    })


@librarian_required
def librarian_book_detail(request, book_id):
    user_id = request.session.get('user_id')
    librarian = get_librarian(user_id)
    if not librarian:
        return render(request, 'librarian/access_denied.html')

    branch_id = librarian['BRANCH_ID']
    branch_name = librarian['BRANCH_NAME']

    book = execute_single("""
        SELECT * FROM vw_books
        WHERE book_id = :book_id
    """, {'book_id': book_id})

    if not book:
        request.session['error'] = "Book not found!!!"
        return redirect('librarian_books')

    # author(s) of the book
    authors = book['AUTHORS'].split(', ') if book['AUTHORS'] else []

    # copies in librarian's branch
    branch_copies = execute_query("""
        SELECT 
            bc.copy_id,
            bc.status,
            bc.condition,
            bc.condition_notes,
            bc.acquisition_date,
            bc.last_status_change,
            s.code AS shelf_code,
            s.location_note AS shelf_location
        FROM book_copies bc
        JOIN shelves s ON bc.shelf_id = s.shelf_id
        WHERE bc.book_id = :book_id
            AND s.branch_id = :branch_id
        ORDER BY s.code, bc.copy_id
    """, {'book_id': book_id, 'branch_id': branch_id})

    # copies in other branches
    other_branches = execute_query("""
        SELECT
            branch_name,
            total_copies,
            available_copies
        FROM vw_book_branches
        WHERE book_id = :book_id
            AND branch_id != :branch_id
        ORDER BY branch_name
    """, {'book_id': book_id, 'branch_id': branch_id})

    # shelves in librarian's branch (used by add-copy form)
    shelves = execute_query("""
        SELECT shelf_id, code, location_note
        FROM shelves
        WHERE branch_id = :branch_id
        ORDER BY code
    """, {'branch_id': branch_id})

    message = request.session.pop('message', None)
    error = request.session.pop('error', None)

    return render(request, 'librarian/book_detail.html', {
        'book': book,
        'authors': authors,
        'branch_copies': branch_copies,
        'other_branches': other_branches,
        'shelves': shelves,
        'branch_name': branch_name,
        'branch_id': branch_id,
        'message': message,
        'error': error,
    })


@librarian_required
def librarian_add_copy(request, book_id):
    # add a copy to librarian's branch
    user_id = request.session.get('user_id')
    librarian = get_librarian(user_id)
    if not librarian:
        return render(request, 'librarian/access_denied.html')

    branch_id = librarian['BRANCH_ID']

    if request.method == 'POST':
        shelf_id = request.POST.get('shelf_id')
        condition = request.POST.get('condition', 'NEW')

        if not shelf_id:
            request.session['error'] = "Please select a shelf!!!"
            return redirect('librarian_book_detail', book_id=book_id)

        # verify if the shelf is in this branch
        shelf = execute_single("""
            SELECT * FROM shelves
            WHERE shelf_id = :shelf_id
                AND branch_id = :branch_id
        """, {'shelf_id': int(shelf_id), 'branch_id': branch_id})

        if not shelf:
            request.session['error'] = "Invalid shelf selection!!!"
            return redirect('librarian_book_detail', book_id=book_id)

        execute_command("""
            INSERT INTO book_copies (book_id, shelf_id, acquisition_date, condition, status)
            VALUES (:book_id, :shelf_id, SYSDATE, :condition, 'AVAILABLE')
        """, {'book_id': book_id, 'shelf_id': int(shelf_id), 'condition': condition})

        request.session['message'] = "Copy added successfully!"
        return redirect('librarian_book_detail', book_id=book_id)

    return redirect('librarian_book_detail', book_id=book_id)


# notifications
@librarian_required
def librarian_notifications(request):
    user_id = request.session.get('user_id')
    librarian = get_librarian(user_id)
    if not librarian:
        return render(request, 'librarian/access_denied.html')

    error = request.session.pop('error', None)

    notifications = execute_query("""
        SELECT * FROM vw_notifications
        WHERE user_id = :user_id
    """, {'user_id': user_id})

    return render(request, 'librarian/notifications.html', {
        'notifications': notifications,
        'error': error
    })
