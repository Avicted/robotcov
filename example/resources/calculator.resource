*** Settings ***
Documentation       Keywords on top of the Calculator library.
Library             ../libraries/Calculator.py


*** Keywords ***
Sum Should Be
    [Documentation]    Add two numbers and compare the result.
    [Arguments]    ${a}    ${b}    ${expected}
    ${actual} =    Add    ${a}    ${b}
    Should Be Equal As Integers    ${actual}    ${expected}

Divide Or Report
    [Documentation]    Return the quotient, or the text ``undefined`` for a zero divisor.
    [Arguments]    ${a}    ${b}
    IF    ${b} == 0
        RETURN    undefined
    ELSE
        ${result} =    Divide    ${a}    ${b}
        RETURN    ${result}
    END

Sum All
    [Documentation]    Add every number in a list.
    [Arguments]    @{numbers}
    VAR    ${total} =    ${0}
    FOR    ${n}    IN    @{numbers}
        ${total} =    Add    ${total}    ${n}
    END
    RETURN    ${total}

Never Called
    [Documentation]    No test calls this keyword, on purpose: robotcov reports it as missed.
    Log    unreachable
