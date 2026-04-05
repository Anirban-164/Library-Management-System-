-- When a user's role changes FROM MEMBER to something else,
-- clean up the members table (and dependent rows) automatically.
CREATE OR REPLACE TRIGGER trg_remove_member_on_role_change
AFTER UPDATE OF role ON users
FOR EACH ROW
WHEN (OLD.role <> NEW.role)
DECLARE
    v_old_role_name roles.role_name%TYPE;
    v_member_id members.member_id%TYPE;
BEGIN
    SELECT role_name INTO v_old_role_name
    FROM roles
    WHERE role_id = :OLD.role;

    SELECT member_id INTO v_member_id
    FROM members
    WHERE user_id = :OLD.user_id;

    IF v_old_role_name = 'MEMBER' THEN
        -- remove dependent rows
        DELETE FROM reservations WHERE member_id = v_member_id;
        DELETE FROM members WHERE member_id = v_member_id;
    END IF;
EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
END;
/


-- check if the borrowing was based on a reservation
CREATE OR REPLACE TRIGGER trg_fulfill_reservation_on_borrow
AFTER INSERT ON borrowings
FOR EACH ROW
DECLARE
    v_book_id NUMBER;
    v_res_id NUMBER;
BEGIN
    SELECT book_id INTO v_book_id
    FROM book_copies
    WHERE copy_id = :NEW.copy_id;

    SELECT reservation_id INTO v_res_id
    FROM reservations
    WHERE
        book_id = v_book_id
        AND member_id = :NEW.member_id
        AND status IN ('ACTIVE', 'ACCEPTED')
    ORDER BY reserve_date
    FETCH FIRST 1 ROW ONLY;

    UPDATE reservations
    SET status = 'FULFILLED'
    WHERE reservation_id = v_res_id;
EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
    -- no reservation, normal borrowing
END;
/


-- check fopr any active reservations if a book is returned
CREATE OR REPLACE TRIGGER trg_reservation_notify_on_return
AFTER UPDATE OF status ON book_copies
FOR EACH ROW
WHEN (
    NEW.status = 'AVAILABLE'
    AND OLD.status != 'AVAILABLE'
)
DECLARE
    v_reservation reservations%ROWTYPE;
    v_book_title books.title%TYPE;
    v_branch_id NUMBER;
    v_member_card members.CARD_NUMBER%TYPE;

    CURSOR c_librarians IS
        SELECT user_id FROM LIBRARIANS
        WHERE branch_id = v_branch_id;

BEGIN
    SELECT branch_id INTO v_branch_id
    FROM shelves WHERE shelf_id = :NEW.shelf_id;

    -- find the oldest active reservation for this book
    SELECT r.* INTO v_reservation
    FROM reservations r
    WHERE r.book_id = :NEW.book_id
        AND r.status = 'ACTIVE'
        AND r.branch_id = v_branch_id
    ORDER BY r.reserve_date
    FETCH FIRST 1 ROW ONLY;

    SELECT card_number INTO v_member_card
    FROM members
    WHERE member_id = v_reservation.member_id;

    SELECT title INTO v_book_title
    FROM books WHERE book_id = :NEW.book_id;

    -- create notification
    FOR lib IN c_librarians LOOP
        INSERT INTO notifications (user_id, type, subject, description, status, multicast)
        VALUES (
            lib.user_id,
            'NEW_RESERVATION',
            'Reserved book returned: ' || v_book_title,
            'Returned book "' || v_book_title || '" has an active reservation by ' || v_member_card || '. Reservation ID: ' || v_reservation.reservation_id,
            'PENDING',
            v_reservation.reservation_id
        );
    END LOOP;

EXCEPTION
WHEN NO_DATA_FOUND THEN
    NULL; -- no reservation, nothing to do
END;
/


-- send notifications to admins when someone applies for membership
CREATE OR REPLACE TRIGGER trg_notify_on_application
AFTER INSERT ON membership_applications
FOR EACH ROW
WHEN (NEW.status = 'PENDING')
DECLARE
    v_membership_type VARCHAR2(10);

    CURSOR v_staff IS
        SELECT u.user_id FROM users u
        JOIN ROLES r ON r.role_id = u.role
        LEFT JOIN librarians l on l.user_id = u.user_id
        WHERE r.ROLE_NAME = 'ADMIN'
            OR ( r.ROLE_NAME = 'LIBRARIAN' AND l.employment_status = 'ACTIVE'); 

BEGIN
    SELECT mt.type_name INTO v_membership_type
    FROM membership_types mt
    WHERE mt.type_id = :NEW.type_id;


    FOR staff IN v_staff LOOP
        INSERT INTO notifications (user_id, type, subject, description, sent_time, multicast)
        VALUES (
            staff.user_id,
            'NEW_APPLICATION',
            'New Membership requested. Application ID: ',
            'User ' || :NEW.user_id || ' has applied for membership. Type: ' || v_membership_type,
            SYSTIMESTAMP,
            :NEW.application_id
        );
    END LOOP;

EXCEPTION
  WHEN NO_DATA_FOUND THEN NULL;
END;
/


CREATE OR REPLACE TRIGGER trg_del_notification_on_app_approval
AFTER UPDATE OF status ON membership_applications
FOR EACH ROW
WHEN(
    NEW.status = 'APPROVED'
    AND OLD.status = 'PENDING'
)
DECLARE
BEGIN
    DELETE FROM notifications
    WHERE
        TYPE = 'NEW_APPLICATION'
        AND multicast = :NEW.application_id
        AND user_id <> :NEW.reviewed_by;

EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
END;
/


-- send notifications to librarians when someone reserves a book in his branch
CREATE OR REPLACE TRIGGER trg_notify_librarian_on_reserve
AFTER INSERT ON reservations
FOR EACH ROW
DECLARE
    v_member_card VARCHAR2(50);
    v_book_title VARCHAR2(200);
    v_description CLOB;

  CURSOR c_librarians IS
    SELECT DISTINCT l.user_id
    FROM LIBRARIANS l
    WHERE l.employment_status = 'ACTIVE'
    AND l.BRANCH_ID = :NEW.BRANCH_ID;
BEGIN
    IF :NEW.branch_id IS NULL THEN RETURN;
    END IF;

    SELECT CARD_NUMBER INTO v_member_card
    FROM MEMBERS m
    WHERE m.member_id = :NEW.member_id;

    SELECT title INTO v_book_title
    FROM books where book_id = :NEW.book_id;

    v_description := v_member_card || ' reserved ' || v_book_title || ' book.' || 'The reservation id is ' || :NEW.RESERVATION_ID;

    FOR lib IN c_librarians LOOP
        INSERT INTO NOTIFICATIONS
            (user_id,type,subject,description,sent_time,multicast)
        VALUES
            (lib.user_id,
            'NEW_RESERVATION',
            'RESERVATION DONE. RESERVATION ID:' ||  :NEW.RESERVATION_ID,
            v_description,
            SYSTIMESTAMP,
            :NEW.RESERVATION_ID
            );
    END LOOP;
EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
END;
/


CREATE OR REPLACE TRIGGER trg_del_notifications_on_accept
AFTER UPDATE OF status ON RESERVATIONS
FOR EACH ROW
WHEN(
    NEW.status = 'ACCEPTED'
    AND OLD.status = 'ACTIVE'
)
DECLARE
BEGIN
    DELETE FROM notifications
    WHERE
        TYPE = 'NEW_RESERVATION'
        AND multicast = :NEW.RESERVATION_ID
        AND user_id IN (
            SELECT user_id
            FROM LIBRARIANS
            WHERE branch_id <> :NEW.branch_id
        );
EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
END;
/


CREATE OR REPLACE TRIGGER trg_notify_user_on_reserve
AFTER UPDATE OF status ON reservations
FOR EACH ROW
WHEN(
    NEW.status = 'ACCEPTED'
    AND OLD.status = 'ACTIVE'
)
DECLARE
    v_user_id NUMBER;
    v_book_title books.title%TYPE;
    v_branch_name branches.name%TYPE;
BEGIN
    v_user_id := fn_get_user_id(:NEW.member_id);
 
    SELECT title INTO v_book_title
    FROM books
    WHERE book_id = :NEW.book_id;

    SELECT name INTO v_branch_name
    FROM branches
    WHERE branch_id = :NEW.branch_id;

    INSERT INTO NOTIFICATIONS (user_id, type, subject, description, multicast)
    VALUES(
        v_user_id,
        'RESERVATION_READY',
        'Book Available: ' || v_book_title,
        'Your reserved book "' || v_book_title || '" is now available for pickup at ' || v_branch_name || '. Reservation ID: ' || :NEW.reservation_id,
        :NEW.RESERVATION_ID
    );
    
EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
END;
/


CREATE OR REPLACE TRIGGER trg_notify_on_fine
AFTER INSERT ON fines
FOR EACH ROW
DECLARE
    v_user_id NUMBER;
    v_book_title VARCHAR2(300);
BEGIN
    SELECT fn_get_user_id(b.member_id), bk.title
    INTO v_user_id, v_book_title
    FROM borrowings b
    JOIN book_copies bc ON b.copy_id = bc.copy_id
    JOIN books bk ON bc.book_id = bk.book_id
    WHERE b.issue_id = :NEW.issue_id;

    INSERT INTO notifications (user_id, type, subject, description, multicast)
    VALUES (
        v_user_id,
        'FINE_ALERT',
        'Fine Issued: ' || :NEW.amount,
        'A fine of ' || :NEW.amount || ' has been issued for overdue return of "' || v_book_title || '". Due in ' || :NEW.overdue_days || ' overdue days.',
        :NEW.fine_id
    );
EXCEPTION WHEN OTHERS THEN NULL;
END;
/


-- notify member about fine when fine is paid
CREATE OR REPLACE TRIGGER trg_notify_on_payment
AFTER INSERT ON payments
FOR EACH ROW
DECLARE
    v_user_id NUMBER;
    v_settled NUMBER;
    v_note VARCHAR2(200);
BEGIN
    -- find user
    SELECT
        m.user_id,
        f.settled
    INTO v_user_id, v_settled
    FROM fines f
    JOIN borrowings b ON b.issue_id = f.issue_id
    JOIN members m ON m.member_id = b.member_id
    WHERE f.fine_id = :NEW.fine_id;

    v_note := 'Successfully paid BDT ' || :NEW.amount || ' for your Fine ID ' || :NEW.fine_id || '.';

    IF v_settled = 0 THEN
        v_note := v_note || ' You still have unpaid fines. Check for more details...';
    ELSE
        v_note := v_note || ' Remeber to take change if applicable';
    END IF;

    INSERT INTO NOTIFICATIONS (user_id, type, subject, description, multicast)
    VALUES(
        v_user_id,
        'FINE_ALERT',
        'Payment received',
        v_note,
        :NEW.payment_id
    );
    
EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
END;
/


