import AuditCore.Facts
import AuditTests.World

/-!
# Tests of the propositions

Each kind of finding the checks make, stated over the invented world and proved the way a run's
generated theorems are: by giving the places in the data that show it, and letting the kernel
evaluate the rest. No proof here uses `native_decide`, and `#print axioms` shows that each one
rests only on Lean's standard axiom `propext`.
-/

namespace AuditTests.Proofs

open AuditCore AuditCore.Facts AuditTests.World

/-- The publisher's relations say `alpha` cites `beta`, repealed from 1 January 2022. -/
theorem alpha_cites_repealed_beta :
    CitesRepealedNorm alpha beta ⟨20220101⟩ ⟨20261209⟩ .current :=
  ⟨0, by decide +kernel⟩

/-- Provision `alpha/1` cites `beta` as a whole while `beta` is repealed. -/
theorem alpha_1_cites_repealed_beta :
    ProvisionCitesRepealedNorm alpha beta "alpha/1" ⟨20200101⟩ ⟨20220101⟩ ⟨20261209⟩ .current :=
  ⟨0, 0, 0, by decide +kernel⟩

/-- Provision `alpha/2` cites number 5 of `beta`, which `beta/5` carries while `beta` is
repealed: on the last day of 2021, that is still to come. -/
theorem alpha_2_cites_provision_of_repealed_beta :
    CitesProvisionOfRepealedNorm alpha beta "alpha/2" ⟨20200101⟩ "5" "beta/5" ⟨20210101⟩
      ⟨20220101⟩ ⟨20211231⟩ .future :=
  ⟨1, 0, 0, 0, 1, by decide +kernel⟩

/-- Provision `alpha/2` cites number 5 of `beta`, whose wording from 1 January 2021 records its
repeal. -/
theorem alpha_2_cites_repealed_beta_5 :
    CitesRepealedProvision alpha beta "alpha/2" ⟨20200101⟩ "5" "beta/5" ⟨20210101⟩ .repealed
      ⟨20261209⟩ .current :=
  ⟨1, 0, 0, 0, 1, by decide +kernel⟩

/-- Provision `alpha/3` cites number 9 of `beta`, which no provision of `beta` carries. -/
theorem alpha_3_cites_missing_beta_9 :
    CitesMissingProvision alpha beta "alpha/3" ⟨20200101⟩ "9" :=
  ⟨2, 0, 0, by decide +kernel⟩

/-- Provision `alpha/4`, in its first wording, cites number 5 of its own norm, which no
provision carries until after that wording ends. -/
theorem alpha_4_cites_missing_alpha_5 :
    CitesMissingProvision alpha alpha "alpha/4" ⟨20200101⟩ "5" :=
  ⟨3, 0, 0, by decide +kernel⟩

/-- `gamma` ends on 15 January 2017, before it comes into force on 1 February 2017. -/
theorem gamma_ends_before_it_starts : NormEndsBeforeItStarts gamma ⟨20170201⟩ ⟨20170115⟩ := by
  decide +kernel

/-- Provision `delta/1` has a version from 1 January 2021, replaced by one from 1 June 2020. -/
theorem delta_1_versions_out_of_order :
    VersionEndsBeforeItStarts delta "delta/1" ⟨20210101⟩ ⟨20200601⟩ :=
  ⟨0, 0, by decide +kernel⟩

/-- Provision `delta/2` has a version from 1 March 2021, after it expires on 31 December 2020. -/
theorem delta_2_version_after_expiry :
    ExpiresBeforeVersion delta "delta/2" ⟨20210301⟩ ⟨20201231⟩ :=
  ⟨1, 1, by decide +kernel⟩

/-- `gamma` amends `beta`, by the publisher's relations, and is published before it. -/
theorem gamma_amends_beta_before_it_exists :
    AmendsBeforeItExists gamma beta ⟨20170101⟩ ⟨20180601⟩ :=
  ⟨by decide +kernel, .inl ⟨0, by decide +kernel⟩⟩

/-- `epsilon` makes a version of `delta/3`, and is published before `delta`. -/
theorem epsilon_amends_delta_before_it_exists :
    AmendsBeforeItExists epsilon delta ⟨20190101⟩ ⟨20200101⟩ :=
  ⟨by decide +kernel, .inr ⟨2, 0, by decide +kernel⟩⟩

/-- On 1 January 2020, `alpha/6` and `alpha/6-2` both carry the number 6. -/
theorem alpha_numbers_6_twice : SharedNumber alpha "6" ⟨20200101⟩ ["alpha/6", "alpha/6-2"] :=
  ⟨[(5, 0), (6, 0)], by decide +kernel⟩

/--
info: 'AuditTests.Proofs.alpha_cites_repealed_beta' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms alpha_cites_repealed_beta

/--
info: 'AuditTests.Proofs.alpha_1_cites_repealed_beta' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms alpha_1_cites_repealed_beta

/--
info: 'AuditTests.Proofs.alpha_2_cites_provision_of_repealed_beta' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms alpha_2_cites_provision_of_repealed_beta

/--
info: 'AuditTests.Proofs.alpha_2_cites_repealed_beta_5' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms alpha_2_cites_repealed_beta_5

/--
info: 'AuditTests.Proofs.alpha_3_cites_missing_beta_9' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms alpha_3_cites_missing_beta_9

/--
info: 'AuditTests.Proofs.alpha_4_cites_missing_alpha_5' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms alpha_4_cites_missing_alpha_5

/--
info: 'AuditTests.Proofs.gamma_ends_before_it_starts' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms gamma_ends_before_it_starts

/--
info: 'AuditTests.Proofs.delta_1_versions_out_of_order' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms delta_1_versions_out_of_order

/--
info: 'AuditTests.Proofs.delta_2_version_after_expiry' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms delta_2_version_after_expiry

/--
info: 'AuditTests.Proofs.gamma_amends_beta_before_it_exists' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms gamma_amends_beta_before_it_exists

/--
info: 'AuditTests.Proofs.epsilon_amends_delta_before_it_exists' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms epsilon_amends_delta_before_it_exists

/--
info: 'AuditTests.Proofs.alpha_numbers_6_twice' depends on axioms:
[propext]
-/
#guard_msgs (whitespace := lax) in
#print axioms alpha_numbers_6_twice

end AuditTests.Proofs
