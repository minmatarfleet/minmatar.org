"""A certificate's guides, in order: one value for a save and for Undo."""

from django.core.exceptions import ValidationError

from learning.models import Certificate, CertificateLearning, Learning


def guide_slugs(certificate: Certificate) -> list[str]:
    return [
        link.learning.slug
        for link in certificate.certificate_learnings.select_related(
            "learning"
        )
    ]


def set_guides(certificate: Certificate, slugs: list[str]) -> None:
    """Replace the guides. All of them have to be there still."""
    by_slug = {
        guide.slug: guide for guide in Learning.objects.filter(slug__in=slugs)
    }
    if gone := [slug for slug in slugs if slug not in by_slug]:
        raise ValidationError(f"No guide is called {', '.join(gone)} now.")
    certificate.certificate_learnings.all().delete()
    CertificateLearning.objects.bulk_create(
        CertificateLearning(
            certificate=certificate, learning=by_slug[slug], order=index
        )
        for index, slug in enumerate(slugs)
    )
