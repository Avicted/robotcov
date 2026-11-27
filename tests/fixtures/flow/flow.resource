*** Keywords ***
Used
    Log    hi
    IF    ${TRUE}
        Log    a
    ELSE IF    ${FALSE}
        Log    b
    ELSE
        Log    c
    END
    IF    ${FALSE}    Log    inline
    FOR    ${i}    IN    @{EMPTY}
        Log    x
    END
    FOR    ${i}    IN    1    2
        Log    ${i}
    END
    TRY
        Fail    boom
    EXCEPT    boom
        Log    caught
    ELSE
        Log    noexc
    FINALLY
        Log    fin
    END
    ${v} =    Set Variable
    ...    1
    RETURN    ${v}

Unused
    Log    never

Fails Early
    Fail    stop
    Log    after failure
