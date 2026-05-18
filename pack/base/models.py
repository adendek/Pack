
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator


class Breed(models.Model):
    """
    Represents a specific dog breed and its physical/behavioral traits.

    Attributes:
        name (str): The common name of the breed (e.g., Golden Retriever).
        weight_min (float): The typical minimum weight for the breed in kg.
        weight_max (float): The typical maximum weight for the breed in kg.
        is_dangerous (bool): True if the breed is on the local legally restricted/dangerous list.
        is_hunting (bool): True if the breed is historically or functionally a hunting dog.
    """
    name = models.CharField(max_length=50)
    weight_min = models.FloatField()
    weight_max = models.FloatField()
    is_dangerous = models.BooleanField()
    is_hunting = models.BooleanField()

    def __str__(self):
        return self.name


class Dog(models.Model):
    """
    Represents an individual dog profile on the Wataha platform.

    Attributes:
        name (str): The dog's given name.
        age (int): The dog's age in years.
        breed (ForeignKey): The Breed instance this dog belongs to.
    """
    name = models.CharField(max_length=20)
    age = models.IntegerField()
    breed = models.ForeignKey(Breed, on_delete=models.CASCADE)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    def __str__(self):
        # Fixed: You can't directly add a string to a model instance object (self.breed).
        # Using an f-string safely extracts the breed name.
        return f"{self.name} - {self.breed.name}"



class Brand(models.Model):
    name = models.CharField(max_length=55)
    colors = models.JSONField()
    logo = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class Affinity(models.Model):
    """
    Model representing Google Affinity.
    """
    name = models.CharField(max_length=50)
    description = models.CharField(max_length=2000)

    def __str__(self):
        return self.name


class AffinityKeyword(models.Model):
    """
    A keyword associated to a given Google Affinity.
    """
    name = models.CharField(max_length=100)
    affinity = models.ForeignKey(Affinity, on_delete=models.CASCADE)

    def __str__(self):
        return self.name


class UserRequest(models.Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    description = models.TextField()
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE)
    time = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Brand: {self.brand},  Campaign description: {self.description}"


class ProcessedAffinity(models.Model):
    affinity = models.ForeignKey(Affinity, on_delete=models.CASCADE)
    user_request = models.ForeignKey(UserRequest, on_delete=models.CASCADE)
    priority = models.IntegerField(null=True)
    score = models.FloatField(default=0)
    was_selected = models.BooleanField(default=False)


class ContentTypeChoices(models.IntegerChoices):
    VIDEO = 1
    IMAGE = 2

class Query(models.Model):
    orientation = ['horizontal', 'vertical', 'square', 'any']
    people_gender = ['female', 'male', 'both', 'any']
    people_age = ['infants', 'children', 'teenagers', '20s', '30s', '40s', '50s', '60s', 'older', 'any']
    people_number = ['1', '2', '3', '4', 'any']
    people_ethnicity = ['african', 'african_american', 'black', 'brazilian', 'chinese', 'caucasian', 'east_asian',
                        'hispanic', 'japanese', 'middle_eastern', 'native_american', 'pacific_islander', 'south_asian',
                        'southeast_asian', 'other', 'any']
    user_request = models.ForeignKey(UserRequest, on_delete=models.CASCADE)
    use_adobe = models.BooleanField(default=False)
    use_shutterstock = models.BooleanField(default=True)
    use_mediapool = models.BooleanField(default=False)
    content_type = models.IntegerField(choices=ContentTypeChoices.choices,
                                       default=ContentTypeChoices.VIDEO)
    limit = models.IntegerField(default=50, validators=[MinValueValidator(1), MaxValueValidator(1000)])
    orientation = models.CharField(choices=[(x, x) for x in orientation], default='any', max_length=20)
    age = models.CharField(choices=[(x, x) for x in people_age], default='any', max_length=20)
    gender = models.CharField(choices=[(x, x) for x in people_gender], default='any', max_length=20)
    ethnicity = models.CharField(choices=[(x, x) for x in people_ethnicity], default='any', max_length=30)
    number = models.CharField(choices=[(x, x) for x in people_number], default='any', max_length=10)

    def __str__(self):
        """Describe the query in a human-readable way, ready to embed into HTML.

        Returns:
            String with the following information about the query:
             - used content providers
             - limit (how many videos / images to fetch)
             - content type (video / image)
             - orientation (horizontal / vertical / square / any)
             - any additional filters (age / gender / ethnicity / number of people)
        """
        content_type_dict = {key: value.lower() for key, value in dict(ContentTypeChoices.choices).items()}
        content_providers = []
        additional_filters = []
        if self.use_adobe:
            content_providers.append('Adobe')
        if self.use_shutterstock:
            content_providers.append('Shutterstock')
            for param_name in ['age', 'gender', 'ethnicity', 'number']:
                if getattr(self, param_name) != 'any':
                    additional_filters.append(f"people_{param_name}: {getattr(self, param_name)}")
        if self.use_mediapool:
            content_providers.append('Bayer Media Pool')
        additional_filters_str = ''
        if len(additional_filters) > 0:
            additional_filters_str = ', ' + ', '.join(additional_filters)
        return f"Selected content providers: {', '.join(content_providers)}<br>" \
               f"Selected filters: limit: {self.limit}, " \
               f"content_type: {content_type_dict[self.content_type]}, " \
               f"orientation: {self.orientation}{additional_filters_str}"


class ContentSourceChoices(models.IntegerChoices):
    ADOBE = 1
    SHUTTERSTOCK = 2
    MEDIA_POOL = 3
    OTHER = 4


class Footage(models.Model):
    id = models.BigIntegerField(primary_key=True)
    source = models.IntegerField(choices=ContentSourceChoices.choices,
                                 default=ContentSourceChoices.SHUTTERSTOCK)
    content_type = models.IntegerField(choices=ContentTypeChoices.choices,
                                       default=ContentTypeChoices.VIDEO)
    title = models.TextField()
    thumbnail = models.URLField(blank=True, null=True)
    url = models.URLField(blank=True, null=True)
    purchased = models.BooleanField(default=False)
    path = models.TextField(null=True)
    thumbnail_path = models.TextField(null=True)
    reusable = models.BooleanField(default=True)
    added_by = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    license_end = models.DateTimeField(blank=True, null=True)


class ProcessedFootage(models.Model):
    footage = models.ForeignKey(Footage, on_delete=models.CASCADE)
    user_request = models.ForeignKey(UserRequest, on_delete=models.CASCADE)
    affinity = models.ForeignKey(ProcessedAffinity, on_delete=models.CASCADE)
    updated_query = models.ForeignKey(Query, on_delete=models.CASCADE, blank=True, null=True)
    color_score = models.FloatField(null=True, default=0)
    relevance_score = models.FloatField(null=True, default=0)
    total_score = models.FloatField(null=True, default=0)
    was_selected = models.BooleanField(null=True, default=False)
    start_time = models.FloatField(null=True, default=0)
    speed = models.FloatField(null=True, default=1)


class TemplateFile(models.Model):
    path = models.TextField()
    thumbnail_path = models.TextField()
    user_request = models.ForeignKey(UserRequest, on_delete=models.CASCADE)
    slots = models.JSONField()
    width = models.IntegerField(null=True, validators=[MinValueValidator(1), MaxValueValidator(5000)])
    height = models.IntegerField(null=True, validators=[MinValueValidator(1), MaxValueValidator(5000)])
    reusable = models.BooleanField(default=True)
    added_by = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    license_end = models.DateTimeField(blank=True, null=True)


class AdsQuery(models.Model):
    template = models.ForeignKey(TemplateFile, on_delete=models.CASCADE)
    width = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5000)])
    height = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5000)])
    slots = models.JSONField()
    aff_nmax = models.JSONField()
    user_request = models.ForeignKey(UserRequest, on_delete=models.CASCADE)


class Video(models.Model):
    template = models.ForeignKey(TemplateFile, on_delete=models.CASCADE)
    footages = models.ManyToManyField(ProcessedFootage)
    footage_order = models.JSONField(null=True)
    ads_query = models.ForeignKey(AdsQuery, on_delete=models.CASCADE, null=True)
    path = models.TextField(null=True)
    was_selected = models.BooleanField(default=False)
    user_request = models.ForeignKey(UserRequest, on_delete=models.CASCADE)
    