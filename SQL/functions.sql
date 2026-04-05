-- login helper
-- 0 -> invalid id/pass
-- -1 -> inactive acc
CREATE OR REPLACE FUNCTION fn_authenticate_user(
    p_email VARCHAR2,
    p_password VARCHAR2
)
RETURN NUMBER IS
    v_user_id NUMBER;
    v_is_active NUMBER;

BEGIN
    SELECT u.user_id, u.is_active
    INTO v_user_id, v_is_active
    FROM users u
    WHERE
        u.email = p_email
        AND u.password = p_password;

    IF v_is_active = 0
        THEN RETURN -1;
    ELSE RETURN v_user_id;
    END IF;

EXCEPTION
    WHEN NO_DATA_FOUND THEN RETURN 0;
END;
/


-- count active borrowings for a member
CREATE OR REPLACE FUNCTION fn_active_borrowing_count(p_member_id NUMBER)
RETURN NUMBER IS
    cnt NUMBER;
BEGIN
    SELECT COUNT(*) INTO cnt
    FROM borrowings
    WHERE member_id = p_member_id
       AND return_date IS NULL;
    RETURN cnt;
END;
/


-- get member_id from user_id
CREATE OR REPLACE FUNCTION fn_get_member_id(p_user_id NUMBER)
RETURN NUMBER IS
    v_member_id NUMBER;
BEGIN
    SELECT member_id INTO v_member_id
    FROM members
    WHERE user_id = p_user_id;
    RETURN v_member_id;
EXCEPTION
    WHEN NO_DATA_FOUND THEN RETURN NULL;
END;
/

-- get user_id from member_id
CREATE OR REPLACE FUNCTION fn_get_user_id(p_member_id NUMBER)
RETURN NUMBER IS
    v_user_id NUMBER;
BEGIN
    SELECT user_id INTO v_user_id
    FROM members
    WHERE member_id = p_member_id;
    RETURN v_user_id;
EXCEPTION
    WHEN NO_DATA_FOUND THEN RETURN NULL;
END;
/


-- get role_id from role_name
CREATE OR REPLACE FUNCTION fn_get_role_id(p_role_name VARCHAR2)
RETURN NUMBER IS
    v_role_id NUMBER;
BEGIN
    SELECT role_id INTO v_role_id
    FROM roles
    WHERE role_name = p_role_name;
    RETURN v_role_id;
EXCEPTION
    WHEN NO_DATA_FOUND THEN RETURN NULL;
END;
/

-- check if user exists
-- 1 = true, 0 = false
CREATE OR REPLACE FUNCTION fn_email_exists(p_email VARCHAR2)
RETURN NUMBER IS
    cnt NUMBER;
BEGIN
    SELECT COUNT(*) INTO cnt
    FROM users
    WHERE LOWER(email) = LOWER(p_email);
    RETURN(
        CASE
            WHEN cnt > 0 THEN 1
            ELSE 0
        END
    );
END;
/

-- new user
-- 0 -> invalid role
-- -1 -> existing mail
CREATE OR REPLACE FUNCTION fn_register_user(
    p_full_name VARCHAR2,
    p_email VARCHAR2,
    p_password VARCHAR2,
    p_role_name VARCHAR2 DEFAULT 'NON-MEMBER'
)
RETURN NUMBER IS
    v_user_id NUMBER;
    v_role_id NUMBER;
BEGIN
    SAVEPOINT flag;
    v_role_id := fn_get_role_id(p_role_name);
    
    IF fn_email_exists(p_email) = 1 THEN return -1;
    END IF;

    INSERT INTO users (full_name, email, password, role, is_active)
    VALUES (p_full_name, p_email, p_password, v_role_id, 1)
    RETURNING user_id INTO v_user_id;

    -- log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        new_value, 
        description)
    VALUES (
        v_user_id,
        'REGISTER',
        'USER',
        v_user_id,
        'name=' || p_full_name || ', email=' || p_email || ', role=' || p_role_name,
        'New user registered'
    );

    RETURN v_user_id;
EXCEPTION
    WHEN OTHERS THEN
        ROLLBACK TO flag;
    RETURN -2;
END;
/


-- next membership card generator
CREATE OR REPLACE FUNCTION fn_next_card_number
RETURN VARCHAR2 IS
    v_card_no NUMBER;
    next_card VARCHAR2(8);
BEGIN
    SAVEPOINT flag;
    SELECT NVL(MAX(TO_NUMBER(SUBSTR(card_number, 5))), 0)
    INTO v_card_no FROM members;
    next_card := 'MBR-' || LPAD(v_card_no + 1 , 4, '0');
    RETURN next_card;
END;
/


-- approval
CREATE OR REPLACE FUNCTION fn_approve_application(
    p_application_id NUMBER,
    p_admin_id NUMBER
) RETURN NUMBER IS
    v_app_status VARCHAR2(10);
    v_user_id NUMBER;
    v_type_id NUMBER;
    v_phone VARCHAR2(11);
    v_address CLOB;
    v_card VARCHAR2(15);
    v_member_id NUMBER;
BEGIN
    SAVEPOINT flag;
    SELECT
        status,
        user_id,
        type_id,
        phone,
        address
    INTO
        v_app_status,
        v_user_id,
        v_type_id,
        v_phone,
        v_address
    FROM membership_applications
    WHERE application_id = p_application_id;

    IF v_app_status != 'PENDING' THEN
        RETURN -2;
    END IF;

    UPDATE membership_applications
    SET
        status = 'APPROVED',
        reviewed_by = p_admin_id,
        reviewed_at = SYSTIMESTAMP
    WHERE application_id = p_application_id;

    v_member_id := fn_create_membership(v_user_id, v_type_id, v_phone, v_address);

    --log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        old_value, 
        new_value, 
        description)
    VALUES (
        p_admin_id,
        'APPROVE_APPLICATION',
        'MEMBERSHIP_APPLICATION',
        p_application_id,
        'status=PENDING',
        'status=APPROVED, member_id=' || v_member_id,
        'Application ' || p_application_id || ' approved by admin ' || p_admin_id);

    RETURN v_member_id;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO flag;
        return 0;
    WHEN OTHERS THEN
        ROLLBACK TO flag;
        RETURN -5;
END;
/


-- rejection
CREATE OR REPLACE PROCEDURE sp_reject_application(
    p_application_id IN NUMBER,
    p_admin_id IN NUMBER,
    p_reason IN VARCHAR2,
    p_success OUT NUMBER
) IS
    v_status VARCHAR2(20);
BEGIN
    SAVEPOINT flag;
    SELECT status INTO v_status
    FROM membership_applications
    WHERE application_id = p_application_id;

    IF v_status != 'PENDING' THEN
        p_success := -1;
        RETURN;
    END IF;

    UPDATE membership_applications
    SET
        status = 'REJECTED',
        reviewed_by = p_admin_id,
        reviewed_at = SYSTIMESTAMP,
        rejection_reason = p_reason
    WHERE application_id = p_application_id;

    -- log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        old_value, 
        new_value, 
        description)
    VALUES (
        p_admin_id,
        'REJECT_APPLICATION',
        'MEMBERSHIP_APPLICATION',
        p_application_id,
        'status=PENDING',
        'status=REJECTED',
        'Application ' || p_application_id || ' rejected by admin ' || p_admin_id);

    p_success := 1;
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        p_success := 0;
        ROLLBACK TO flag;
    WHEN OTHERS THEN
        p_success := -2;
        ROLLBACK TO flag;        
END;
/


-- renew
CREATE OR REPLACE PROCEDURE sp_renew_membership(
    p_member_id IN NUMBER,
    p_success OUT NUMBER
) IS
    v_total_due NUMBER := 0;
BEGIN
    SAVEPOINT flag;
    SELECT SUM(amount)
    INTO v_total_due
    FROM vw_fines
    WHERE member_id = p_member_id
        AND settled = 0;

    -- restrict renewal if has too much fines unpaid
    IF v_total_due > 500 THEN
        p_success := -1;
        RETURN;
    END IF;

    UPDATE members
    SET
        expiry_date = ADD_MONTHS(GREATEST(expiry_date, SYSDATE), 12),
        membership_status = 1
    WHERE member_id = p_member_id;

    p_success := SQL%ROWCOUNT;

    -- log
    IF p_success > 0 THEN
        INSERT INTO audit_logs (
            user_id, 
            action, 
            entity_type, 
            entity_id, 
            description)
        VALUES (
            NULL,
            'RENEW_MEMBERSHIP',
            'MEMBER',
            p_member_id,
            'Membership renewed for member ' || p_member_id
        );
    END IF;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        p_success := 0;
        ROLLBACK TO flag;
    WHEN OTHERS THEN
        p_success := -2;
        ROLLBACK TO flag;    
END;
/


-- cancel memebership
-- 0 -> not found
-- -1 -> active borrowings
-- 1 -> success
CREATE OR REPLACE FUNCTION fn_cancel_membership(
    p_member_id NUMBER,
    p_admin_id NUMBER
) RETURN NUMBER IS
    v_user_id  NUMBER;
    v_borrowings NUMBER;
BEGIN
    SAVEPOINT flag;
    v_user_id := fn_get_user_id(p_member_id);

    -- check for unreturned borrowings
    SELECT COUNT(*) INTO v_borrowings
    FROM borrowings
    WHERE member_id = p_member_id AND return_date IS NULL;

    IF v_borrowings > 0 THEN
        RETURN -1;
        -- can't cancel if member has some books with him
    END IF;

    -- deactivate membership
    UPDATE members
    SET membership_status = 0
    WHERE member_id = p_member_id;

    -- change role back to NON-MEMBER
    UPDATE users
    SET role = fn_get_role_id('NON-MEMBER')
    WHERE user_id = v_user_id;

    -- log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        old_value, 
        new_value, 
        description)
    VALUES (
        p_admin_id,
        'CANCEL_MEMBERSHIP',
        'MEMBER',
        p_member_id,
        'membership_status=1',
        'membership_status=0, role=NON-MEMBER',
        'Membership cancelled for member ' || p_member_id || ' by admin ' || p_admin_id
    );

    RETURN 1;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RETURN 0;
        ROLLBACK TO FLAG;
    WHEN OTHERS THEN
        RETURN -2;
        ROLLBACK TO FLAG;    
END;
/


-- check if a user is librarian
CREATE OR REPLACE FUNCTION fn_get_librarian_id(p_user_id NUMBER)
RETURN NUMBER IS
    v_librarian_id NUMBER;
BEGIN
    SELECT librarian_id INTO v_librarian_id
    FROM librarians
    WHERE user_id = p_user_id;
    RETURN v_librarian_id;
EXCEPTION
    WHEN NO_DATA_FOUND THEN RETURN NULL;
END;
/

-- create account on behalf of consumer
SET DEFINE OFF;
CREATE OR REPLACE PROCEDURE sp_librarian_create_user(
    p_full_name IN VARCHAR2,
    p_email IN VARCHAR2,
    p_password IN VARCHAR2,
    p_type_id IN NUMBER,
    p_phone IN VARCHAR2,
    p_address IN VARCHAR2,
    p_librarian_uid IN NUMBER,
    p_user_id OUT NUMBER,
    p_member_id OUT NUMBER
) IS
BEGIN
    -- using existing procedures
    p_user_id := fn_register_user(p_full_name, p_email, p_password, 'NON-MEMBER');

    IF p_user_id = -1 THEN
        -- user exists
        SELECT user_id INTO p_user_id
        FROM USERS
        WHERE p_email = EMAIL;

        IF FN_GET_MEMBER_ID(p_user_id) IS NULL THEN
            -- update old number and pass
            UPDATE USERS
            SET password = p_password
            WHERE email = p_email;
        ELSE
            -- member already exists
            p_member_id := -1;
            RETURN;
        END IF;
    END IF;

    p_member_id := fn_create_membership(p_user_id, p_type_id, p_phone, p_address);
EXCEPTION
    WHEN NO_DATA_FOUND THEN p_member_id := -2;
END;
/


--add author
CREATE OR REPLACE FUNCTION fn_add_author(
    p_full_name VARCHAR2,
    p_email VARCHAR2
) RETURN NUMBER IS
    v_author_id NUMBER;
    v_exists NUMBER;
BEGIN
    SAVEPOINT FLAG;
    SELECT
        COUNT(*) INTO v_exists
    FROM authors
    WHERE
        email = p_email;

    IF v_exists <> 0 THEN RETURN -1;
    END IF;

    INSERT INTO authors (full_name, email)
    VALUES (p_full_name, p_email)
    RETURNING author_id INTO v_author_id;
        -- audit log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        new_value, 
        description)
    VALUES (NULL, 
            'ADD_AUTHOR', 
            'AUTHOR',
             v_author_id,
            'name=' || p_full_name || ', email=' || p_email,
            'New author added: ' || p_full_name);

    RETURN v_author_id;
EXCEPTION
    WHEN OTHERS THEN 
        ROLLBACK TO FLAG;
        RETURN 0;
END;
/


-- reserve book
-- 0 -> not found
-- -1 -> membership invalid or expired
-- -2 _> reservation already pending
-- -3 -> too many reservations
CREATE OR REPLACE FUNCTION fn_reserve_book(
    p_book_id NUMBER,
    p_member_id NUMBER,
    p_branch_id NUMBER DEFAULT NULL
) RETURN NUMBER IS
    v_reservation_id NUMBER;
    v_mem_status NUMBER;
    v_expiry DATE;
    v_max_allowed NUMBER;
    v_existing NUMBER;
    v_active_count NUMBER;
    v_book_exists NUMBER;
BEGIN
    SAVEPOINT FLAG;
    -- validate book
    SELECT COUNT(*) INTO v_book_exists
    FROM books WHERE book_id = p_book_id;

    IF v_book_exists = 0 THEN
        RETURN 0;
    END IF;

    SELECT
        m.membership_status,
        m.expiry_date,
        mt.max_active_borrowings
    INTO v_mem_status, v_expiry, v_max_allowed
    FROM members m
    JOIN membership_types mt ON m.type_id = mt.type_id
    WHERE m.member_id = p_member_id;

    -- validate membership
    IF v_mem_status = 0 OR v_expiry < SYSDATE THEN
        RETURN -1;
        -- invalid or expired
    END IF;

    -- check if member already has active reservation for this book
    SELECT COUNT(*) INTO v_existing
    FROM reservations
    WHERE book_id = p_book_id
        AND member_id = p_member_id
        AND status = 'ACTIVE';

    IF v_existing > 0 THEN
        RETURN -2;
    END IF;

    -- check reservation limit
    SELECT COUNT(*) INTO v_active_count
    FROM reservations
    WHERE
        member_id = p_member_id
        AND status = 'ACTIVE';

    IF v_active_count >= v_max_allowed THEN
        return -3;

    END IF;

    -- confirm reservation
    INSERT INTO reservations (book_id, member_id, branch_id, reserve_date, status)
    VALUES (p_book_id, p_member_id, p_branch_id, SYSTIMESTAMP, 'ACTIVE')
    RETURNING reservation_id INTO v_reservation_id;

        -- audit log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        new_value, 
        description)
    VALUES (
        NULL,  
        'RESERVE_BOOK', 
        'RESERVATION', 
        v_reservation_id,
        'book_id=' || p_book_id || ', member_id=' || p_member_id || ', branch_id=' || NVL(TO_CHAR(p_branch_id), 'ANY'),
        'Book ' || p_book_id || ' reserved by member ' || p_member_id);

    RETURN v_reservation_id;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO FLAG;
        return -5;
    WHEN OTHERS THEN
        return -4;
        ROLLBACK TO FLAG;    
END;
/


CREATE OR REPLACE FUNCTION fn_accept_reservation(
    p_reservation_id NUMBER,
    p_librarian_id NUMBER
) RETURN NUMBER IS
    v_status VARCHAR2(20);
    v_book_id NUMBER;
    v_branch_id NUMBER;
    v_copy_id NUMBER;
BEGIN
    SAVEPOINT FLAG;
    SELECT
        status,
        book_id,
        BRANCH_ID
    INTO v_status, v_book_id, v_branch_id
    FROM RESERVATIONS
    WHERE reservation_id = p_reservation_id;

    IF v_status != 'ACTIVE' THEN RETURN -1;
    END IF;

    -- find a available copy in the branch
    SELECT bc.copy_id INTO v_copy_id
    FROM book_copies bc
    JOIN shelves s ON bc.shelf_id = s.shelf_id
    JOIN librarians l ON l.branch_id = s.branch_id
    WHERE bc.book_id = v_book_id
        AND bc.status = 'AVAILABLE'
        AND l.librarian_id = p_librarian_id
        AND (v_branch_id IS NULL
            OR s.branch_id = v_branch_id)
    FETCH FIRST 1 ROW ONLY;

    -- mark book as reserved
    UPDATE book_copies
    SET STATUS = 'RESERVED',
        last_status_change = SYSTIMESTAMP
    WHERE copy_id  = v_copy_id;

    UPDATE Reservations
    SET STATUS = 'ACCEPTED'
    WHERE reservation_id = p_reservation_id;
        -- audit log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        old_value, 
        new_value, 
        description)
    VALUES (
        NULL, 
        'ACCEPT_RESERVATION', 
        'RESERVATION', 
        p_reservation_id,
        'status=ACTIVE',
        'status=ACCEPTED, copy_id=' || v_copy_id,
        'Reservation ' || p_reservation_id || ' accepted by librarian ' || p_librarian_id);

    RETURN v_copy_id;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO FLAG; 
        RETURN 0;
    WHEN OTHERS THEN
        ROLLBACK TO FLAG;
        RETURN -5;
END;
/


-- cancel reservation
CREATE OR REPLACE PROCEDURE sp_cancel_reservation(
    p_reservation_id IN NUMBER,
    p_member_id IN NUMBER,
    p_message OUT VARCHAR2
) IS
    v_status VARCHAR2(10);
    v_member_id NUMBER;
BEGIN
    SAVEPOINT FLAG;
    SELECT status, member_id
    INTO v_status, v_member_id
    FROM reservations
    WHERE reservation_id = p_reservation_id;

    IF v_member_id != p_member_id THEN
        p_message := 'Get Lost. Not your reservation -_-';
        RETURN;
    END IF;

    IF v_status != 'ACTIVE' THEN
        p_message := 'Reservation not active';
        RETURN;
    END IF;

    UPDATE reservations
    SET status = 'CANCELLED'
    WHERE reservation_id = p_reservation_id;
    p_message := 'success';

        -- audit log
    INSERT INTO audit_logs(
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        old_value, 
        new_value, 
        description)
    VALUES (NULL, 
        'CANCEL_RESERVATION', 
        'RESERVATION', 
        p_reservation_id,
        'status=ACTIVE',
        'status=CANCELLED',
        'Reservation ' || p_reservation_id || ' cancelled by member ' || p_member_id);

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        p_message := 'Reservation not found';
        ROLLBACK TO FLAG;
    WHEN OTHERS THEN
        p_message := 'Some error occured';
        ROLLBACK TO FLAG;
END;
/


-- reservation cancelled by admin/ librarian
CREATE OR REPLACE PROCEDURE sp_admin_cancel_reservation(
    p_reservation_id IN NUMBER,
    p_admin_id IN NUMBER,
    p_success OUT NUMBER
) IS
    v_reservation reservations%ROWTYPE;
    v_role roles.role_name%TYPE;
    v_copy_id NUMBER;
    v_librarian librarians%ROWTYPE;
BEGIN
    SAVEPOINT FLAG;
    SELECT * INTO v_reservation
    FROM reservations
    WHERE reservation_id = p_reservation_id;

    -- check for librarian validation
    IF fn_get_librarian_id(p_admin_id) IS NOT NULL THEN
        SELECT * INTO v_librarian
        FROM LIBRARIANS
        WHERE user_id = p_admin_id;
        
        IF v_librarian.employment_status <> 'ACTIVE' OR v_librarian.branch_id <>v_reservation.branch_id THEN
            p_success := -2;
            RETURN;
        END IF;
    END IF;

    IF v_reservation.status NOT IN ('ACTIVE', 'ACCEPTED') THEN
        p_success := -1;
        -- already processed
        RETURN;
    ELSIF v_reservation.status = 'ACCEPTED' THEN
        SELECT copy_id INTO v_copy_id
        FROM book_copies
        WHERE
            book_id = v_reservation.book_id
            AND status = 'RESERVED'
        ORDER BY last_status_change
        FETCH FIRST 1 ROWS ONLY;

        UPDATE book_copies
        SET status = 'AVAILABLE', last_status_change = SYSTIMESTAMP
        WHERE copy_id = v_copy_id;
    END IF;

    UPDATE reservations SET status = 'CANCELLED'
    WHERE reservation_id = p_reservation_id;
    p_success := 1;
        -- audit log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        old_value, 
        new_value, 
        description)
    VALUES (p_admin_id, 
        'ADMIN_CANCEL_RESERVATION', 
        'RESERVATION', 
        p_reservation_id,
        'status=' || v_reservation.status,
        'status=CANCELLED',
        'Reservation ' || p_reservation_id || ' cancelled by admin/librarian ' || p_admin_id);

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO FLAG;
        p_success := 0;
    WHEN OTHERS THEN
        ROLLBACK TO FLAG;
        p_success := -7;
END;
/


-- return book and calculate fines
CREATE OR REPLACE PROCEDURE sp_return_book(
    p_issue_id IN NUMBER,
    p_success OUT NUMBER,
    p_fine_amount OUT NUMBER
)
AS
    v_copy_id NUMBER;
    v_member_id NUMBER;
    v_due_date DATE;
    v_return_date DATE;
    v_overdue_days NUMBER;
    v_fine_per_day NUMBER;
    v_grace_days NUMBER;
BEGIN
    SAVEPOINT FLAG;
    -- Get borrowing details
    SELECT
        copy_id,
        member_id,
        due_date,
        return_date
    INTO v_copy_id, v_member_id, v_due_date, v_return_date
    FROM borrowings
    WHERE issue_id = p_issue_id;
    
    -- already returned
    IF v_return_date IS NOT NULL THEN
        p_success := -1;
        RETURN;
    END IF;
    
    -- update borrowing status
    UPDATE borrowings
    SET return_date = SYSTIMESTAMP
    WHERE issue_id = p_issue_id;
    
    -- update book copy status
    UPDATE book_copies
    SET status = 'AVAILABLE',
        last_status_change = SYSTIMESTAMP
    WHERE copy_id = v_copy_id;
    p_success := 1;

    -- calculate fine if overdue
    v_overdue_days := TRUNC(SYSDATE - v_due_date);
    IF v_overdue_days > 0 THEN
        SELECT
            mt.fine_per_day,
            mt.grace_days
        INTO v_fine_per_day, v_grace_days
        FROM members m
        JOIN membership_types mt ON m.type_id = mt.type_id
        WHERE m.member_id = v_member_id;

        IF v_overdue_days < v_grace_days THEN
            p_fine_amount := 0;
            ROLLBACK TO FLAG;
            RETURN;
        END IF;
        
        p_fine_amount := (v_overdue_days - v_grace_days) * v_fine_per_day;

        -- gernerate fine
        INSERT INTO fines (
            issue_id,
            amount,
            overdue_days,
            calculated_at
        )
        VALUES (
            p_issue_id,
            p_fine_amount,
            v_overdue_days,
            SYSTIMESTAMP
        );

    ELSE p_fine_amount := 0;
    END IF;
    -- audit log
    INSERT INTO audit_logs (
        user_id, 
        action, 
        entity_type, 
        entity_id, 
        old_value, 
        new_value, 
        description)
    VALUES (
        NULL, 
        'RETURN_BOOK', 
        'BORROWING', 
        p_issue_id,
        'copy_id=' || v_copy_id || ', status=BORROWED',
        'status=AVAILABLE, fine=' || NVL(TO_CHAR(p_fine_amount), '0'),
        'Book returned for issue ' || p_issue_id || ', member ' || v_member_id);
    
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO FLAG;
        p_success := 0;
    WHEN OTHERS THEN
        ROLLBACK TO FLAG;
        p_success := -2;    
END sp_return_book;
/


-- pay for fine
CREATE OR REPLACE FUNCTION fn_settle_fine(
    p_fine_id NUMBER,
    p_amount NUMBER,
    p_method VARCHAR2,
    p_librarian_id NUMBER,
    p_note VARCHAR2
)
RETURN NUMBER IS
    v_settled NUMBER;
    v_fine_amount NUMBER;

BEGIN
    SAVEPOINT FLAG;
    SELECT
        f.settled,
        f.amount - NVL(SUM(p.amount), 0) AS amount_unpaid
    INTO v_settled, v_fine_amount
    FROM fines f
    LEFT JOIN payments p ON p.fine_id = f.fine_id
    WHERE f.fine_id = p_fine_id
    GROUP BY f.settled, f.amount;

    IF v_settled = 1 THEN
        RETURN -1;
        -- already paid
    END IF;
    
    IF v_fine_amount <= p_amount THEN
        UPDATE fines SET settled = 1
        WHERE fine_id = p_fine_id;
        v_settled := 1;
    ELSE
        -- still has some due
        v_settled := 2;
    END IF;

    INSERT INTO payments (fine_id, amount, paid_at, method, processed_by, note)
    VALUES(
        p_fine_id,
        LEAST(v_fine_amount, p_amount),
        SYSTIMESTAMP,
        p_method,
        p_librarian_id,
        p_note
    );

    -- audit log
    INSERT INTO audit_logs (user_id, action, entity_type, entity_id, old_value, new_value, description)
    VALUES (
        NULL, 
        'SETTLE_FINE', 
        'FINE', 
        p_fine_id,
        'amount_due=' || v_fine_amount,
        'paid=' || LEAST(v_fine_amount, p_amount) || ', settled=' || v_settled || ', method=' || p_method,
        'Payment of ' || LEAST(v_fine_amount, p_amount) || ' for fine ' || p_fine_id || ' by librarian ' || p_librarian_id);

    RETURN v_settled;
EXCEPTION
    WHEN NO_DATA_FOUND THEN 
        ROLLBACK TO FLAG;
        RETURN 0;
    WHEN OTHERS THEN
        ROLLBACK TO FLAG;
        RETURN -2;    
END;
/


CREATE OR REPLACE PROCEDURE sp_issue_book_to_member(
    p_member_id IN NUMBER,
    p_copy_id IN NUMBER,
    p_librarian_id IN NUMBER,
    p_loan_days IN NUMBER,
    success OUT NUMBER
)
AS
    v_user_id NUMBER;
BEGIN
    SAVEPOINT FLAG;
    INSERT INTO borrowings(member_id, copy_id, librarian_id, issue_date, due_date)
    VALUES(
        p_member_id,
        p_copy_id,
        p_librarian_id,
        SYSTIMESTAMP,
        SYSTIMESTAMP + p_loan_days
    );

    UPDATE book_copies
    SET STATUS = 'BORROWED',
        last_status_change = SYSTIMESTAMP
    WHERE copy_id = p_copy_id;

    -- find user_id oof the librarian
    SELECT user_id INTO v_user_id
    FROM librarians
    WHERE librarian_id = p_librarian_id;

    INSERT INTO AUDIT_LOGS(
        user_id,
        action,
        entity_type,
        entity_id,
        new_value,
        description
    ) VALUES (
        v_user_id,
        'ISSUE_BOOK',
        'LIBRARIAN',
        p_librarian_id,
        'copy id:' || p_copy_id || ' member id:' || p_member_id,
        'ISSUING BOOKS TO THE MEMBER' || p_member_id
    );

    success := 1;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO FLAG;
        success := -1;
    WHEN OTHERS THEN
        ROLLBACK TO FLAG;
        success := -2;
END;
/
commit;