# Rejection reasons

When a reviewer denies a corporation application, the Deny dialog asks why (#3539). The reviewer picks one reason and
may add a note of up to 500 characters. The Deny button stays disabled until a reason is picked.

| Code | Shown as |
| --- | --- |
| `no_reply` | Stopped replying |
| `requirements` | Doesn't meet our requirements |
| `not_a_fit` | Not a fit for this corporation |
| `other_corp` | Better fit for another corporation |
| `security` | Security concern |
| `other` | Other |

The list lives in `EveCorporationApplication.REJECTION_REASON_CHOICES` (`backend/applications/models.py`) and
`APPLICATION_REJECTION_REASONS` (`frontend/app/src/helpers/corporations/application_rejection.ts`); change both together.

## Who sees it

Recruiters only. The reason and note are stored on the application (`rejection_reason`, `rejection_note`) and returned
by `GET /api/applications/corporations/{corporation_id}/applications/{application_id}` to reviewers, who see them on the
application page under "Why it was denied". The API returns `null` for both to the applicant, even when the applicant
also reviews that corporation's applications.

The applicant's Discord thread never carries them. The rejection notice there says the application wasn't accepted and
links to the alliance's corporation list (`/alliance/corporations/list/`), so a no from one corporation points the pilot
to another instead of ending their search. Before this, almost no rejected pilots applied again.

Older rejections have no reason (empty in the database, `null` in the API).

## Reading the data

`applications_evecorporationapplication.rejection_reason` is a plain column, so recruitment reports can count reasons by
corporation and month (for example in Metabase).
