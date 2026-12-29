"""我的规则: one standing rule that watches the holdings after every close (the loop on top of ``core.rule_check``).

    store      the versions of the rule, what the evenings said, what he answered (``desk.sqlite3``)
    starts     from which session a version counts, and which versions a stock is under
    look       what the rule asks for as it stands now, and what is said of it
    cases      what he did and did not do as the rule asked, for the warnings before a change and the reflection
    service    the answers of ``/api/my-rule``
    review     those that look back: the reflection, the present rule beside another one, and both on earlier prices; with
    reflect    the table of the reflection and its sentences,
    compare    what is said about two rules on his own trades,
    earlier    and purchases assumed every month
    proposal   a rule the assistant drafted, confirmed with one click
    words      every sentence of them

The calculation is that of 按规则对账, cut at the last close. Nothing here recommends a trade, sends an order or stops a booking."""
