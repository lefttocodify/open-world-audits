import AuditCore.Span

/-!
# Tests of days and spans

How a day is written, how a span lies beside a day, and when a norm and each version of a provision
are in force, as `AuditCore.Span` reads the model's dates.
-/

namespace AuditTests.Span

open AuditCore

#guard (⟨20260101⟩ : Day).iso == "2026-01-01"
#guard (⟨9990315⟩ : Day).iso == "0999-03-15"

#guard Day.ofIso "2028-02-29" == some ⟨20280229⟩
#guard Day.ofIso "2026-02-29" == none
-- The day before, across the end of a month, of February in and out of a leap year, and of a year.
#guard [⟨20260115⟩, ⟨20260701⟩, ⟨20260801⟩, ⟨20280301⟩, ⟨20260301⟩, ⟨20000301⟩, ⟨21000301⟩,
    ⟨20260101⟩].map Day.previous ==
  [⟨20260114⟩, ⟨20260630⟩, ⟨20260731⟩, ⟨20280229⟩, ⟨20260228⟩, ⟨20000229⟩, ⟨21000228⟩, ⟨20251231⟩]

/-- An invented norm with the given status and dates, and the given provisions. -/
def norm (status : Status) (published inForceFrom ended : Option Day)
    (articles : List Article := []) : Norm :=
  { jurisdiction := "ZZ", id := "ZZ-T-9", slug := "test", status, published, inForceFrom, ended
    relations := [], articles
    source := { rawSha256 := "", url := "https://laws.zz.example/test", language := "en"
                authentic := true } }

-- In force from the day it came into force, or else the day it was published.
#guard (norm .inForce (some ⟨20191201⟩) (some ⟨20200101⟩) none).span == Span.from' ⟨20200101⟩
#guard (norm .inForce (some ⟨20191201⟩) none none).span == Span.from' ⟨20191201⟩
-- Up to the day it ended.
#guard (norm .repealed none (some ⟨20200101⟩) (some ⟨20220101⟩)).span ==
  ⟨⟨20200101⟩, some ⟨20220101⟩⟩
-- Repealed with no day given: no day in force, and no day from which it is repealed.
#guard !(norm .repealed none (some ⟨20200101⟩) none).span.nonempty
#guard (norm .repealed none (some ⟨20200101⟩) none).endedOn == none
-- Spent is not repealed.
#guard (norm .spent none (some ⟨20200101⟩) (some ⟨20220101⟩)).endedOn == none

/-- An invented provision with versions from 2020, 2022 and 2024, which expires in 2023. -/
def article : Article :=
  { id := "test/1", anchor := none, expires := some ⟨20230101⟩
    versions := [2020, 2022, 2024].map fun y =>
      { start := ⟨y * 10000 + 101⟩, madeBy := "ZZ-T-9", numbers := ["1"], refs := []
        notice := none } }

/-- The invented norm in force from 2021 to 2025, holding `article`. -/
def holder : Norm := norm .repealed none (some ⟨20210101⟩) (some ⟨20250101⟩) [article]

-- A raw span runs to the next version, whatever the norm and the expiry say.
#guard article.rawSpan 0 == some ⟨⟨20200101⟩, some ⟨20220101⟩⟩
#guard article.rawSpan 2 == some (Span.from' ⟨20240101⟩)
#guard article.rawSpan 3 == none
-- A version's span is cut by its norm's span and by the provision's expiry.
#guard holder.versionSpan article 0 == some ⟨⟨20210101⟩, some ⟨20220101⟩⟩
#guard holder.versionSpan article 1 == some ⟨⟨20220101⟩, some ⟨20230101⟩⟩
#guard !((holder.versionSpan article 2).map Span.nonempty).getD true

-- Spans share a day only when they overlap; the first day after a span is not in it.
#guard (Span.from' ⟨20200101⟩).overlaps ⟨⟨20190101⟩, some ⟨20200102⟩⟩
#guard !(Span.from' ⟨20200101⟩).overlaps ⟨⟨20190101⟩, some ⟨20200101⟩⟩
#guard !(⟨⟨20190101⟩, some ⟨20200101⟩⟩ : Span).contains ⟨20200101⟩

-- The day before a span, its first day, its last day and the day after it.
#guard [⟨20191231⟩, ⟨20200101⟩, ⟨20211231⟩, ⟨20220101⟩].map
    (⟨⟨20200101⟩, some ⟨20220101⟩⟩ : Span).timing == [.future, .current, .current, .past]
#guard (Span.from' ⟨20200101⟩).timing ⟨99991231⟩ == .current

end AuditTests.Span
