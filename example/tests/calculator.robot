*** Settings ***
Documentation       Tests for the calculator keywords.
Resource            ../resources/calculator.resource


*** Test Cases ***
Adds Two Numbers
    [Documentation]    The simple path.
    Sum Should Be    2    3    5

Divides
    [Documentation]    The ELSE branch of Divide Or Report.
    ${q} =    Divide Or Report    6    3
    Should Be Equal As Numbers    ${q}    2

Sums A List
    [Documentation]    FOR with iterations; the empty list is never tried.
    ${total} =    Sum All    1    2    3
    Should Be Equal As Integers    ${total}    6
