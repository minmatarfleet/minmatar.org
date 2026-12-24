"""A certificate's guides, in order: one value for a save and for Undo."""

from learning.models import Certificate, CertificateLearning, Learning


def guide_slugs(certificate: Certificate) -> list[str]:
    return [
        link.learning.slug
        for link in certificate.certificate_learnings.select_related(
            "learning"
        )
    ]


def set_guides(certificate: Certificate, slugs: list[str]) -> None:
    """Replace the guides. One deleted since is left out."""
    certificate.certificate_learnings.all().delete()
    by_slug = {
        guide.slug: guide for guide in Learning.objects.filter(slug__in=slugs)
    }
    CertificateLearning.objects.bulk_create(
        CertificateLearning(
            certificate=certificate, learning=by_slug[slug], order=index
        )
        for index, slug in enumerate(slugs)
        if slug in by_slug
    )
