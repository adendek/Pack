from django.contrib import admin

# Register your models here.
from .models import *

admin.site.register(Breed)
admin.site.register(Dog)
admin.site.register(Affinity)
admin.site.register(AffinityKeyword)
admin.site.register(UserRequest)
admin.site.register(Brand)
admin.site.register(ProcessedAffinity)
admin.site.register(Footage)
admin.site.register(ProcessedFootage)
admin.site.register(TemplateFile)
admin.site.register(Video)
admin.site.register(Query)
admin.site.register(AdsQuery)