from django.core.management.base import BaseCommand
from tenants.models import Center, Domain


class Command(BaseCommand):
    help = 'Create a new tenant with its domain'

    def add_arguments(self, parser):
        parser.add_argument('name', type=str, help='Name of the center/tenant')
        parser.add_argument('--domain', type=str, help='Domain name for the tenant (optional)')
        parser.add_argument('--description', type=str, help='Description of the center (optional)')

    def handle(self, *args, **options):
        name = options['name']
        description = options.get('description', '')
        
        # Generate schema name
        schema_name = name.lower().replace(' ', '_').replace('-', '_')
        
        # Ensure uniqueness
        base_schema = schema_name
        counter = 1
        while Center.objects.filter(schema_name=schema_name).exists():
            schema_name = f"{base_schema}_{counter}"
            counter += 1

        try:
            # Create tenant
            tenant = Center(
                schema_name=schema_name,
                name=name,
                description=description
            )
            tenant.save()

            # Create domain
            domain_name = options.get('domain', f"{schema_name}.localhost")
            domain = Domain(
                domain=domain_name,
                tenant=tenant,
                is_primary=True
            )
            domain.save()

            self.stdout.write(
                self.style.SUCCESS(
                    f'Successfully created tenant "{name}" with schema "{schema_name}" and domain "{domain_name}"'
                )
            )

        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error creating tenant: {str(e)}')
            )