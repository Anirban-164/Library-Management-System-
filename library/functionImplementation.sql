CREATE OR REPLACE PROCEDURE sp_issue_book_to_member(
    p_member_id IN borrowings.member_id%TYPE,
    p_copy_id IN borrowings.copy_id%TYPE,
    p_librarian_id IN borrowings.librarian_id%TYPE,
    p_loan_days IN NUMBER,
    success OUT NUMBER
)
AS
BEGIN
    INSERT INTO borrowings(member_id,copy_id,librarian_id,issue_date,due_date)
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
    success := 1;

    INSERT INTO AUDIT_LOGS(
        user_id,
        action,
        entity_type,
        entity_id,
        new_value,
        description
    ) VALUES (
        p_librarian_id,
        'ISSUED BOOK TO MEMBER BY LIBRARIAN',
        'LIBRARIAN',
        p_librarian_id,
        'copy id:' || p_copy_id || ' member id:' || p_member_id,
        'ISSUING BOOKS TO THE MEMBER' || p_member_id
    );
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        success := -1;
        ROLLBACK;
    WHEN OTHERS THEN 
        success := -2;
        ROLLBACK;
END;
/ 