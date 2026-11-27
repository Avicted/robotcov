*** Settings ***
Resource    flow.resource

*** Test Cases ***
Normal
    ${x} =    Used
    Log    ${x}

Failing Keyword
    Run Keyword And Expect Error    stop    Fails Early
