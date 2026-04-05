-- home menu for users
CREATE OR REPLACE VIEW vw_home_stats AS
SELECT
    (SELECT COUNT(*) FROM books) AS total_books,
    (SELECT COUNT(*) FROM authors) AS total_authors,
    (SELECT COUNT(*) FROM members) AS total_members,
    (SELECT COUNT(*) FROM branches) AS total_branches,
    (SELECT COUNT(*) FROM genres) AS total_genres,
    (SELECT COUNT(*) FROM book_copies
        WHERE status = 'AVAILABLE') AS available_copies
FROM DUAL;


-- admin dashboard
CREATE OR REPLACE VIEW vw_admin_dashboard_stats AS
SELECT
    (SELECT COUNT(*) FROM users) AS total_users,
    (SELECT COUNT(*) FROM users
        WHERE is_active = 1) AS active_users,
    (SELECT COUNT(*) FROM users
        WHERE is_active = 0) AS inactive_users,
    (SELECT COUNT(*) FROM members) AS total_members,
    (SELECT COUNT(*) FROM members
        WHERE membership_status = 1) AS active_members,
    (SELECT COUNT(*) FROM members
        WHERE expiry_date < SYSDATE) AS expired_members,
    (SELECT COUNT(*) FROM books) AS total_books,
    (SELECT COUNT(*) FROM book_copies) AS total_copies,
    (SELECT COUNT(*) FROM borrowings) AS total_borrowings,
    (SELECT COUNT(*) FROM borrowings
        WHERE return_date IS NULL) AS active_borrowings,
    (SELECT COUNT(*) FROM borrowings WHERE return_date IS NULL AND due_date < SYSTIMESTAMP) AS overdue,
    NVL((SELECT SUM(amount) FROM fines
        WHERE settled = 0), 0) AS unpaid_fines,
    NVL((SELECT SUM(amount) FROM fines
        WHERE settled = 1), 0) AS collected_fines
FROM DUAL;


-- membership applications count
CREATE OR REPLACE VIEW vw_application_counts AS
SELECT
    COUNT(CASE WHEN status = 'PENDING' THEN 1 END) AS pending_count,
    COUNT(CASE WHEN status = 'APPROVED' THEN 1 END) AS approved_count,
    COUNT(CASE WHEN status = 'REJECTED' THEN 1 END) AS rejected_count
FROM membership_applications;


-- applications
CREATE OR REPLACE VIEW vw_applications AS
SELECT
    a.application_id,
    a.status,
    a.user_id,
    u.full_name,
    a.type_id,
    mt.type_name,
    a.phone,
    u.email,
    a.address,
    a.applied_at,
    a.reviewed_by,
    r.full_name AS reviewer_name,
    a.reviewed_at,
    a.rejection_reason,
    mt.membership_fee,
    mt.max_active_borrowings,
    mt.loan_period_days,
    mt.fine_per_day
FROM membership_applications a
JOIN users u ON a.user_id = u.user_id
JOIN membership_types mt ON a.type_id = mt.type_id
LEFT JOIN users r ON a.reviewed_by = r.user_id;


-- book details
CREATE OR REPLACE VIEW vw_books AS
SELECT 
    b.book_id,
    b.title,
    b.cover_page,
    b.subtitle, 
    (
        SELECT
            LISTAGG(a.full_name, ', ')
            WITHIN GROUP (ORDER BY a.full_name)
        FROM book_authors ba 
        JOIN authors a ON ba.author_id = a.author_id
        WHERE ba.book_id = b.book_id
    ) AS authors,
    p.name AS publisher_name,
    g.name AS genre_name,
    b.isbn13,
    b.publish_year,
    b.language_code,
    b.pages,
    b.description,
    (
        SELECT COUNT(*) FROM book_copies bc
        WHERE bc.book_id = b.book_id
    ) AS total_copies,
    (
        SELECT COUNT(*) FROM book_copies bc
        WHERE bc.book_id = b.book_id AND bc.status = 'AVAILABLE'
    ) AS available_copies
FROM books b
LEFT JOIN publishers p ON b.publisher_id = p.publisher_id
LEFT JOIN genres g ON b.genre_id = g.genre_id;


-- users view
CREATE OR REPLACE VIEW vw_users AS
SELECT
    u.user_id,
    u.full_name,
    u.email,
    u.password,
    r.role_name,
    u.role AS role_id,
    u.is_active,
    u.create_time
FROM users u
JOIN roles r ON u.role = r.role_id;


-- members view
CREATE OR REPLACE VIEW vw_members AS
SELECT
    m.member_id,
    m.card_number,
    m.user_id,
    u.full_name,
    m.phone,
    u.email,
    m.address,
    m.type_id,
    mt.type_name,
    m.membership_status,
    m.activation_date,
    m.expiry_date,
    mt.max_active_borrowings,
    mt.loan_period_days,
    mt.fine_per_day,
    mt.grace_days,
    mt.membership_fee,
    mt.discount_rate
FROM members m
JOIN users u ON m.user_id = u.user_id
JOIN membership_types mt ON m.type_id = mt.type_id;

-- borrowinfg summary
CREATE OR REPLACE VIEW vw_member_borrowings AS
SELECT
    member_id,
    COUNT(*) AS total,
    COUNT(
        CASE WHEN return_date IS NULL
            AND due_date >= SYSTIMESTAMP
        THEN 1
        END
    ) AS active_count,
    COUNT(
        CASE WHEN return_date IS NULL
            AND due_date < SYSTIMESTAMP
        THEN 1
        END
    ) AS overdue_count,
    COUNT(
        CASE WHEN return_date IS NOT NULL
        THEN 1 END
    ) AS returned_count
FROM borrowings
GROUP BY member_id;

-- branches with book count
CREATE OR REPLACE VIEW vw_book_branches AS
SELECT
    bc.book_id,
    b.title,
    b.cover_page,
    b.isbn13,
    b.publish_year,
    g.name AS genre_name,
    p.name AS publisher_name,
    br.branch_id,
    br.name AS branch_name,
    COUNT(bc.copy_id) AS total_copies,
    SUM(CASE WHEN bc.status = 'AVAILABLE' THEN 1 ELSE 0 END) AS available_copies
FROM book_copies bc
JOIN books b ON b.book_id = bc.book_id
JOIN shelves s ON bc.shelf_id = s.shelf_id
JOIN branches br on s.branch_id = br.branch_id
JOIN genres g ON b.genre_id = g.genre_id
LEFT JOIN publishers p ON b.publisher_id = p.publisher_id
GROUP BY bc.book_id, b.title, b.cover_page, b.isbn13, b.publish_year, g.name, p.name, br.branch_id, br.name;

-- Genres with book count
CREATE OR REPLACE VIEW vw_genres AS
SELECT
    g.genre_id,
    g.name,
    (
        SELECT COUNT(*) FROM books b
        WHERE b.genre_id = g.genre_id
    ) AS book_count
FROM genres g;

-- Publishers with book count
CREATE OR REPLACE VIEW vw_publishers AS
SELECT
    p.publisher_id,
    p.name,
    p.website,
    p.email,
    (
        SELECT COUNT(*) FROM books b
        WHERE b.publisher_id = p.publisher_id
    ) AS book_count
FROM publishers p;

-- Authors with book count
CREATE OR REPLACE VIEW vw_authors AS
SELECT
    a.author_id,
    a.full_name,
    a.email,
    (
        SELECT COUNT(*) FROM book_authors ba WHERE ba.author_id = a.author_id
    ) AS book_count
FROM authors a;

-- branches
CREATE OR REPLACE VIEW vw_branches AS
SELECT
    b.branch_id,
    b.name,
    b.phone,
    b.email,
    b.address,
    (SELECT COUNT(*) FROM shelves s WHERE s.branch_id = b.branch_id) AS shelf_count,
    (
        SELECT COUNT(*) FROM librarians l
        WHERE l.branch_id = b.branch_id
            AND l.employment_status = 'ACTIVE'
    ) AS librarian_count
FROM branches b;


-- reservations
CREATE OR REPLACE VIEW vw_reservations AS
SELECT
    r.reservation_id,
    r.book_id,
    bk.title AS book_title,
    r.branch_id,
    bk.cover_page,
    r.member_id,
    m.card_number,
    u.full_name AS member_name,
    u.email AS member_email,
    br.name AS branch_name,
    r.reserve_date,
    r.status,
    (
        SELECT COUNT(*)
        FROM book_copies bc
        WHERE bc.book_id = r.book_id
            AND bc.status = 'AVAILABLE'
            AND (
                r.branch_id IS NULL
                OR bc.shelf_id IN (
                    SELECT s.shelf_id FROM shelves s
                    WHERE s.branch_id = r.branch_id
                )
            )
    ) AS available_copies,
    (
        SELECT COUNT(*)
        FROM book_copies bc
        WHERE bc.book_id = r.book_id
            AND bc.status = 'RESERVED'
            AND (
                r.branch_id IS NULL
                OR bc.shelf_id IN (
                    SELECT s.shelf_id FROM shelves s
                    WHERE s.branch_id = r.branch_id
                )
            )
    ) AS reserved_copies
FROM reservations r
JOIN books bk ON r.book_id = bk.book_id
JOIN members m ON r.member_id = m.member_id
JOIN users u ON m.user_id = u.user_id
LEFT JOIN branches br ON r.branch_id = br.branch_id;


-- borrowings
CREATE OR REPLACE VIEW vw_borrowings AS
SELECT
    b.issue_id,
    b.member_id,
    u.full_name AS member_name,
    m.card_number,
    bk.title AS book_title,
    bk.book_id,
    bk.cover_page,
    bc.copy_id,
    b.issue_date,
    b.due_date,
    b.return_date,
    lu.full_name AS librarian_name,
    b.librarian_id,
    CASE
        WHEN b.return_date IS NOT NULL THEN 'RETURNED'
        WHEN b.due_date < SYSTIMESTAMP THEN 'OVERDUE'
        ELSE 'ACTIVE'
    END AS status,
    CASE
        WHEN b.return_date IS NULL AND b.due_date < SYSTIMESTAMP
        THEN TRUNC(SYSDATE - CAST(b.due_date AS DATE))
        ELSE 0
    END AS days_overdue
FROM borrowings b
JOIN members m ON b.member_id = m.member_id
JOIN users u ON m.user_id = u.user_id
JOIN book_copies bc ON b.copy_id = bc.copy_id
JOIN books bk ON bc.book_id = bk.book_id
LEFT JOIN librarians l ON b.librarian_id = l.librarian_id
LEFT JOIN users lu ON l.user_id = lu.user_id;


-- fines
CREATE OR REPLACE VIEW vw_fines AS
SELECT
    f.fine_id,
    f.issue_id,
    f.amount,
    f.amount - (
        SELECT NVL(SUM(p.amount), 0)
        FROM payments p
        WHERE p.fine_id = f.fine_id
    )  AS amount_unpaid,
    m.member_id,
    m.card_number,
    u.full_name AS member_name,
    bk.title AS book_title,
    f.overdue_days,
    mt.fine_per_day AS daily_rate,
    mt.grace_days AS grace_days_applied,
    f.calculated_at,
    f.settled
FROM fines f
JOIN borrowings b ON f.issue_id = b.issue_id
JOIN members m ON b.member_id = m.member_id
JOIN membership_types mt ON mt.type_id = m.type_id
JOIN users u ON m.user_id = u.user_id
JOIN book_copies bc ON b.copy_id = bc.copy_id
JOIN books bk ON bc.book_id = bk.book_id;


-- librarian dashboard
CREATE OR REPLACE VIEW vw_librarian_dashboard_stats AS
SELECT
    (
        SELECT COUNT(*) FROM members
        WHERE membership_status = 1
    ) AS active_members,
    (
        SELECT COUNT(*) FROM borrowings
        WHERE return_date IS NULL
    ) AS active_borrowings,
    (
        SELECT COUNT(*) FROM borrowings
        WHERE return_date IS NULL
            AND due_date < SYSTIMESTAMP
    ) AS overdue_books,
    (
        SELECT COUNT(*) FROM reservations
        WHERE status = 'ACTIVE'
    ) AS active_reservations,
    (
        SELECT COUNT(*) FROM membership_applications
        WHERE status = 'PENDING'
    ) AS pending_applications,
    NVL((SELECT SUM(amount) FROM fines WHERE settled = 0), 0) AS unpaid_fines,
    (SELECT COUNT(*) FROM books) AS total_books,
    (
        SELECT COUNT(*) FROM book_copies
        WHERE status = 'AVAILABLE'
    ) AS available_copies
FROM DUAL;


-- notificatiions
CREATE OR REPLACE VIEW vw_notifications AS
SELECT
    n.notification_id,
    n.type,
    n.user_id,
    u.full_name,
    m.card_number,
    m.expiry_date,
    n.subject,
    n.description,
    n.sent_time,
    n.read_status
FROM notifications n
JOIN users u ON u.user_id = n.user_id
LEFT JOIN members m ON m.user_id = u.user_id
LEFT JOIN membership_applications a ON a.user_id = u.user_id
    AND a.status = 'PENDING'
WHERE n.status IN ('SENT', 'PENDING');
-- commit