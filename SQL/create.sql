----------------------------------------
-- CORE TABLES
----------------------------------------

CREATE TABLE roles (
  role_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  role_name VARCHAR2(30) UNIQUE NOT NULL,
  description CLOB
);

CREATE TABLE users (
  user_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  full_name VARCHAR2(50) NOT NULL,
  email VARCHAR2(50) UNIQUE NOT NULL,
  password VARCHAR2(32) NOT NULL,
  role NUMBER NOT NULL,
  is_active NUMBER(1) DEFAULT 1 NOT NULL CHECK(is_active IN (0, 1)),
  create_time TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);


-- CREATE TABLE permissions (
--   permission_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
--   code VARCHAR2(50) UNIQUE NOT NULL,
--   description CLOB
-- );


-- CREATE TABLE role_permissions (
--   role_id NUMBER NOT NULL,
--   permission_id NUMBER NOT NULL,
--   CONSTRAINT pk_role_permissions PRIMARY KEY (role_id, permission_id)
-- );


CREATE TABLE branches (
  branch_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name VARCHAR2(50) UNIQUE NOT NULL,
  address CLOB,
  phone VARCHAR2(11),
  email VARCHAR2(50)
);


CREATE TABLE shelves (
  shelf_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  branch_id NUMBER NOT NULL,
  code VARCHAR2(10) NOT NULL,
  location_note CLOB
);

CREATE TABLE librarians (
  librarian_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id NUMBER UNIQUE,
  employee_code VARCHAR2(20) UNIQUE NOT NULL,
  phone VARCHAR2(11),
  branch_id NUMBER NOT NULL,
  hire_date DATE NOT NULL,
  employment_status VARCHAR2(10) NOT NULL
);
ALTER TABLE librarians ADD CONSTRAINT const_status_check CHECK( employment_status IN ('ACTIVE', 'INACTIVE'));


CREATE TABLE publishers (
  publisher_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name VARCHAR2(50) UNIQUE NOT NULL,
  website VARCHAR2(200),
  email VARCHAR2(50)
);


CREATE TABLE authors (
  author_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  full_name VARCHAR2(200) NOT NULL,
  email VARCHAR2(100) UNIQUE
);

CREATE TABLE genres (
  genre_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name VARCHAR2(20) UNIQUE NOT NULL
);


---------------------------------------------------
-- BOOK TABLES
---------------------------------------------------

CREATE TABLE books (
  book_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  isbn13 VARCHAR2(13),
  title VARCHAR2(300) NOT NULL,
  subtitle VARCHAR2(300),
  publisher_id NUMBER,
  genre_id NUMBER NOT NULL,
  publish_year NUMBER,
  language_code VARCHAR2(10),
  pages NUMBER,
  description CLOB
);
ALTER TABLE books ADD cover_page VARCHAR2(500);


CREATE TABLE book_authors (
  id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  book_id NUMBER NOT NULL,
  author_id NUMBER NOT NULL,
  author_order NUMBER DEFAULT 1 NOT NULL,
  CONSTRAINT sk_book_authors UNIQUE (book_id, author_id)
);


CREATE TABLE book_copies (
  copy_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  book_id NUMBER NOT NULL,
  shelf_id NUMBER,
  acquisition_date DATE,
  condition VARCHAR2(10) NOT NULL CHECK (condition IN ('NEW', 'GOOD', 'FAIR', 'POOR', 'DAMAGED', 'LOST')),
  condition_notes CLOB,
  status VARCHAR2(10) DEFAULT 'AVAILABLE' NOT NULL CHECK (status IN ('AVAILABLE', 'BORROWED', 'RESERVED', 'LOST')),
  last_status_change TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);


---------------------------------------------------
-- MEMBERSHIP TABLES
---------------------------------------------------

CREATE TABLE membership_types (
  type_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type_name VARCHAR2(20) UNIQUE NOT NULL,
  max_active_borrowings NUMBER NOT NULL,
  loan_period_days NUMBER NOT NULL,
  fine_per_day NUMBER(10,2) NOT NULL,
  grace_days NUMBER DEFAULT 0 NOT NULL,
  membership_fee NUMBER(10,2) DEFAULT 0 NOT NULL,
  discount_rate NUMBER(5,2) DEFAULT 0 NOT NULL
);


CREATE TABLE members (
  member_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id NUMBER UNIQUE,
  card_number VARCHAR2(15) UNIQUE NOT NULL,
  phone VARCHAR2(20),
  address CLOB,
  type_id NUMBER NOT NULL,
  membership_status NUMBER(1) DEFAULT 1 NOT NULL CHECK (membership_status IN (0, 1)),
  activation_date DATE DEFAULT SYSDATE NOT NULL,
  expiry_date DATE DEFAULT SYSDATE NOT NULL
);



---------------------------------------------------
-- TRANSACTION TABLES
---------------------------------------------------

CREATE TABLE borrowings (
  issue_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  member_id NUMBER NOT NULL,
  copy_id NUMBER NOT NULL,
  librarian_id NUMBER NOT NULL,
  issue_date TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  due_date TIMESTAMP NOT NULL,
  return_date TIMESTAMP,
  return_librarian_id NUMBER,
  CONSTRAINT chk_due CHECK (due_date > issue_date),
  CONSTRAINT chk_return CHECK (return_date IS NULL OR return_date >= issue_date)
);


CREATE TABLE reservations (
  reservation_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  book_id NUMBER NOT NULL,
  member_id NUMBER NOT NULL,
  branch_id NUMBER,
  reserve_date TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  status VARCHAR2(10) DEFAULT 'ACTIVE' NOT NULL CHECK (status IN ('ACTIVE', 'ACCEPTED', 'FULFILLED', 'CANCELLED', 'EXPIRED'))
);
-- ALTER TABLE reservations MODIFY status CHECK (status IN ('ACTIVE', 'ACCEPTED', 'FULFILLED', 'CANCELLED', 'EXPIRED'))


CREATE TABLE fines (
  fine_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  issue_id NUMBER UNIQUE NOT NULL,
  amount NUMBER(10,2) NOT NULL,
  overdue_days NUMBER NOT NULL,
  calculated_at TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  settled NUMBER(1) DEFAULT 0 NOT NULL CHECK (settled IN (0, 1))
);
ALTER TABLE fines drop column grace_days_applied


CREATE TABLE payments (
  payment_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  fine_id NUMBER NOT NULL,
  amount NUMBER(10,2) NOT NULL,
  paid_at TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  method VARCHAR2(20) NOT NULL CHECK (method IN ('CASH', 'CARD', 'BKASH', 'NAGAD', 'ROCKET', 'OTHER')),
  processed_by NUMBER(11),
  note CLOB
);


CREATE TABLE notifications (
  notification_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id NUMBER NOT NULL,
  type VARCHAR2(30) NOT NULL CHECK (type IN ('DUE_REMINDER', 'OVERDUE_ALERT', 'RESERVATION_READY', 'GENERAL', 'FINE_ALERT')),
  subject VARCHAR2(200) NOT NULL,
  description CLOB NOT NULL,
  sent_time TIMESTAMP,
  status VARCHAR2(10) DEFAULT 'PENDING' NOT NULL CHECK (status IN ('PENDING', 'SENT', 'FAILED')),
  read_status VARCHAR2(10) DEFAULT 'UNREAD' NOT NULL CHECK (read_status IN ('READ', 'UNREAD'))
);
ALTER TABLE notifications ADD multicast NUMBER(20);
ALTER TABLE notifications MODIFY type CHECK (type IN ('DUE_REMINDER', 'OVERDUE_ALERT', 'RESERVATION_READY', 'GENERAL', 'FINE_ALERT', 'NEW_APPLICATION', 'NEW_RESERVATION'));


CREATE TABLE audit_logs (
  audit_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id NUMBER,
  action VARCHAR2(50) NOT NULL,
  entity_type VARCHAR2(50) NOT NULL,
  entity_id NUMBER,
  old_value CLOB,
  new_value CLOB,
  description CLOB,
  create_time TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);
ALTER TABLE audit_logs ADD CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users (user_id);



---------------------------------------------------
-- FOREIGN KEY CONSTRAINTS
---------------------------------------------------

ALTER TABLE users ADD CONSTRAINT user_roles FOREIGN KEY (role) REFERENCES roles (role_id);

ALTER TABLE role_permissions ADD CONSTRAINT fk_role_permissions_role FOREIGN KEY (role_id) REFERENCES roles (role_id);
ALTER TABLE role_permissions ADD CONSTRAINT fk_role_permissions_perm FOREIGN KEY (permission_id) REFERENCES permissions (permission_id);

ALTER TABLE shelves ADD CONSTRAINT fk_shelves_branch FOREIGN KEY (branch_id) REFERENCES branches (branch_id);
ALTER TABLE shelves ADD CONSTRAINT uq_branch_code UNIQUE(branch_id, code);

ALTER TABLE librarians ADD CONSTRAINT fk_librarians_user FOREIGN KEY (user_id) REFERENCES users (user_id);
ALTER TABLE librarians ADD CONSTRAINT fk_librarians_branch FOREIGN KEY (branch_id) REFERENCES branches (branch_id);

ALTER TABLE books ADD CONSTRAINT fk_books_publisher FOREIGN KEY (publisher_id) REFERENCES publishers (publisher_id);
ALTER TABLE books ADD CONSTRAINT fk_books_genre FOREIGN KEY (genre_id) REFERENCES genres (genre_id);

ALTER TABLE book_authors ADD CONSTRAINT fk_book_authors_book FOREIGN KEY (book_id) REFERENCES books (book_id);
ALTER TABLE book_authors ADD CONSTRAINT fk_book_authors_author FOREIGN KEY (author_id) REFERENCES authors (author_id);

ALTER TABLE book_copies ADD CONSTRAINT fk_copies_book FOREIGN KEY (book_id) REFERENCES books (book_id);
ALTER TABLE book_copies ADD CONSTRAINT fk_copies_shelf FOREIGN KEY (shelf_id) REFERENCES shelves (shelf_id);

ALTER TABLE members ADD CONSTRAINT fk_members_user FOREIGN KEY (user_id) REFERENCES users (user_id);
ALTER TABLE members ADD CONSTRAINT fk_members_type FOREIGN KEY (type_id) REFERENCES membership_types (type_id);

ALTER TABLE borrowings ADD CONSTRAINT fk_borrowings_member FOREIGN KEY (member_id) REFERENCES members (member_id);
ALTER TABLE borrowings ADD CONSTRAINT fk_borrowings_copy FOREIGN KEY (copy_id) REFERENCES book_copies (copy_id);
ALTER TABLE borrowings ADD CONSTRAINT fk_borrowings_librarian FOREIGN KEY (librarian_id) REFERENCES librarians (librarian_id);
ALTER TABLE borrowings ADD CONSTRAINT fk_borrowings_ret_lib FOREIGN KEY (return_librarian_id) REFERENCES librarians (librarian_id);

ALTER TABLE reservations ADD CONSTRAINT fk_reservations_book FOREIGN KEY (book_id) REFERENCES books (book_id);
ALTER TABLE reservations ADD CONSTRAINT fk_reservations_member FOREIGN KEY (member_id) REFERENCES members (member_id);
ALTER TABLE reservations ADD CONSTRAINT fk_reservations_branch FOREIGN KEY (branch_id) REFERENCES branches (branch_id);

ALTER TABLE fines ADD CONSTRAINT fk_fines_issue FOREIGN KEY (issue_id) REFERENCES borrowings (issue_id);

ALTER TABLE payments ADD CONSTRAINT fk_payments_fine FOREIGN KEY (fine_id) REFERENCES fines (fine_id);

ALTER TABLE notifications ADD CONSTRAINT fk_notifications_user FOREIGN KEY (user_id) REFERENCES users(user_id);



---------------------------------------------------
-- INDEXES
---------------------------------------------------

CREATE INDEX idx_librarians_branch ON librarians (branch_id);
CREATE INDEX idx_librarians_status ON librarians (employment_status);

CREATE INDEX idx_authors_name ON authors (full_name);

CREATE INDEX idx_books_title ON books (title);
CREATE INDEX idx_books_title_subtitle ON books (title, subtitle);

CREATE INDEX idx_book_authors_book ON book_authors (book_id);
CREATE INDEX idx_book_authors_author ON book_authors (author_id);

CREATE INDEX idx_copies_status ON book_copies (status);
CREATE INDEX idx_copies_book ON book_copies (book_id);
CREATE INDEX idx_copies_book_shelf_status ON book_copies (book_id, shelf_id, status);

CREATE INDEX idx_borrowings_member_status ON borrowings (member_id);
CREATE INDEX idx_borrowings_due_date ON borrowings (due_date);
CREATE INDEX idx_borrowings_copy ON borrowings (copy_id);
CREATE INDEX idx_borrowings_member_return ON borrowings (member_id, return_date);
CREATE INDEX idx_borrowings_librarian_date ON borrowings (librarian_id, issue_date);

CREATE INDEX idx_reservations_book ON reservations (book_id);
CREATE INDEX idx_reservations_book_status ON reservations (book_id, status);
CREATE INDEX idx_reservations_member ON reservations (member_id);

CREATE INDEX idx_fines_settled ON fines (settled);

CREATE INDEX idx_payments_fine ON payments (fine_id);

CREATE INDEX idx_notifications_member_status ON notifications (member_id, status);
CREATE INDEX idx_notifications_sent_time ON notifications (sent_time);

CREATE INDEX idx_audit_user_time ON audit_logs (user_id, create_time);
CREATE INDEX idx_audit_time ON audit_logs (create_time);


-- ============================================================
-- ADD-ONS
-- ============================================================

-- MEMBERSHIP APPLICATIONS
CREATE TABLE membership_applications (
  application_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id NUMBER NOT NULL,
  type_id NUMBER NOT NULL,
  phone VARCHAR2(20) NOT NULL,
  address CLOB,
  status VARCHAR2(20) DEFAULT 'PENDING' NOT NULL
    CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
  rejection_reason VARCHAR2(500),
  reviewed_by NUMBER,
  reviewed_at TIMESTAMP,
  applied_at TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,

  CONSTRAINT fk_app_user FOREIGN KEY(user_id) REFERENCES users(user_id),
  CONSTRAINT fk_app_type FOREIGN KEY(type_id) REFERENCES membership_types(type_id),
  CONSTRAINT fk_app_reviewer FOREIGN KEY(reviewed_by) REFERENCES users(user_id)
);

CREATE INDEX idx_app_status ON membership_applications(status);
CREATE INDEX idx_app_user ON membership_applications(user_id);


desc members;

select * from members;