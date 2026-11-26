"""
python manage.py translate_catalog

Fills the French and Arabic texts of the sample categories, colors, products
and photo descriptions (the *_fr and *_ar columns added by modeltranslation).

Safe to run many times: a text that is already filled in (for example one you
edited in the admin) is never overwritten. Rows are found by their English name.
"""
from django.core.management.base import BaseCommand

from catalog.models import Category, Color, Product, ProductImage

# English name -> (French name, Arabic name, French description, Arabic description)
CATEGORIES = {
    'Running T-Shirts': ('T-shirts de course', 'قمصان الجري',
                         'Des t-shirts légers et respirants pour chaque sortie.',
                         'قمصان خفيفة وجيدة التهوية لكل جولة جري.'),
    'Running Shorts': ('Shorts de course', 'شورتات الجري',
                       'Une liberté de mouvement, kilomètre après kilomètre.',
                       'حرية في الحركة، كيلومترًا بعد كيلومتر.'),
    'Tights & Pants': ('Collants et pantalons', 'سراويل ضيقة وسراويل',
                       'Pour les matins froids et les longs sentiers.',
                       'للصباحات الباردة والمسارات الطويلة.'),
    'Jackets': ('Vestes', 'السترات',
                'Protection contre le vent et la pluie en plein air.',
                'حماية من الرياح والمطر في الهواء الطلق.'),
    'Hoodies & Layers': ('Sweats et couches', 'هوديز وطبقات',
                         'Des couches chaudes pour la marche et la récupération.',
                         'طبقات دافئة للمشي وأيام الاستشفاء.'),
    'Accessories': ('Accessoires', 'الإكسسوارات',
                    'Casquettes, chaussettes et essentiels.',
                    'قبعات وجوارب وأساسيات.'),
}

COLORS = {
    'Black': ('Noir', 'أسود'),
    'White': ('Blanc', 'أبيض'),
    'Olive': ('Olive', 'زيتوني'),
    'Sand': ('Sable', 'رملي'),
    'Atlas Red': ('Rouge Atlas', 'أحمر الأطلس'),
    'Navy': ('Bleu marine', 'كحلي'),
    'Stone Gray': ('Gris pierre', 'رمادي حجري'),
}

# English name -> (French name, Arabic name, French description, Arabic description)
PRODUCTS = {
    'Toubkal Trail Tee': (
        'T-shirt Trail Toubkal', 'تيشيرت توبقال للمسارات',
        'Un t-shirt léger à séchage rapide, nommé d’après le plus haut sommet d’Afrique du Nord. '
        'Des empiècements en mesh respirant vous gardent au frais dans les longues montées.',
        'تيشيرت خفيف وسريع الجفاف، سُمّي على اسم أعلى قمة في شمال إفريقيا. '
        'ألواح شبكية جيدة التهوية تبقيك منتعشًا في الصعود الطويل.'),
    'Merzouga Light Tee': (
        'T-shirt léger Merzouga', 'تيشيرت مرزوكة الخفيف',
        'Un tissu ultra-léger pour les jours chauds et la chaleur du désert. Coutures plates et douces, sans frottement.',
        'قماش خفيف جدًا للأيام الحارة وحرارة الصحراء. خياطة ناعمة ومسطحة، بدون احتكاك.'),
    'Essaouira Breeze Tee': (
        'T-shirt Brise d’Essaouira', 'تيشيرت نسيم الصويرة',
        'Côte venteuse, allure tranquille. Un t-shirt à coupe décontractée avec des détails réfléchissants pour les sorties matinales.',
        'ساحل عاصف وإيقاع هادئ. تيشيرت بقصة مريحة وتفاصيل عاكسة للجري في الصباح الباكر.'),
    'Ifrane Running Shorts': (
        'Short de course Ifrane', 'شورت إفران للجري',
        'Short de 5 pouces avec sous-short intégré et poche zippée pour vos clés.',
        'شورت بطول 5 إنشات مع بطانة مدمجة وجيب بسحاب لمفاتيحك.'),
    'Akchour Trail Shorts': (
        'Short trail Akchour', 'شورت أقشور للمسارات',
        'Un short résistant et extensible, conçu pour les sentiers rocheux et les traversées de rivière.',
        'شورت متين ومرن، مصمم للمسارات الصخرية وعبور الأنهار.'),
    'Atlas Thermal Tights': (
        'Collant thermique Atlas', 'سروال الأطلس الحراري',
        'Intérieur gratté pour la chaleur des matins froids en montagne. Zips aux chevilles pour l’enfiler facilement.',
        'بطانة داخلية ناعمة للدفء في صباحات الجبال الباردة. سحابات عند الكاحل لارتدائه بسهولة.'),
    'Agafay Track Pants': (
        'Pantalon de survêtement Agafay', 'سروال أكفاي الرياضي',
        'Un pantalon fuselé pour la marche et l’échauffement. Léger, compressible et silencieux en mouvement.',
        'سروال بقصة مستدقة للمشي والإحماء. خفيف وسهل الطي وهادئ أثناء الحركة.'),
    'Ourika Wind Jacket': (
        'Coupe-vent Ourika', 'سترة أوريكا الواقية من الرياح',
        'Une veste coupe-vent qui se range dans sa propre poche. Pensée pour les vents de la vallée.',
        'سترة واقية من الرياح تُطوى داخل جيبها. مصممة لرياح الوادي.'),
    'Oukaimeden Rain Shell': (
        'Veste de pluie Oukaïmeden', 'سترة أوكايمدن المضادة للمطر',
        'Imperméable et respirante, avec coutures étanchées et capuche réglable pour la météo de montagne.',
        'مقاومة للماء وجيدة التهوية، بخياطة محكمة وقبعة قابلة للتعديل لطقس الجبال.'),
    'Chefchaouen Hoodie': (
        'Sweat à capuche Chefchaouen', 'هودي شفشاون',
        'Un sweat à capuche doux en coton mélangé pour les jours de récupération et les balades en ville.',
        'هودي ناعم من مزيج القطن لأيام الاستشفاء والتنزه في المدينة.'),
    'Imlil Fleece Layer': (
        'Polaire Imlil', 'طبقة إمليل الصوفية',
        'Une polaire à structure grille qui garde la chaleur et laisse s’échapper la transpiration. La couche intermédiaire idéale.',
        'صوف بنسيج شبكي يحفظ الدفء ويسمح بخروج العرق. الطبقة الوسطى المثالية.'),
    'Atlas Running Cap': (
        'Casquette de course Atlas', 'قبعة الأطلس للجري',
        'Une casquette légère avec bandeau anti-transpiration et visière incurvée contre le soleil.',
        'قبعة خفيفة مع شريط لامتصاص العرق وحافة مقوسة للحماية من الشمس.'),
}

# English photo description -> (French, Arabic)
PHOTO_TEXTS = {
    'Man running down a mountain trail': ('Homme descendant un sentier de montagne en courant', 'رجل يجري نزولًا في مسار جبلي'),
    'Runner in a white tee on a dirt path': ('Coureur en t-shirt blanc sur un chemin de terre', 'عدّاء بتيشيرت أبيض على طريق ترابي'),
    'Man running by the sea': ('Homme courant au bord de la mer', 'رجل يجري بجانب البحر'),
    'Man in black shorts running on a road': ('Homme en short noir courant sur une route', 'رجل بشورت أسود يجري على الطريق'),
    'Runner on a mountain edge': ('Coureur au bord d’une montagne', 'عدّاء على حافة جبل'),
    'Runner in the snow': ('Coureur dans la neige', 'عدّاء في الثلج'),
    'Man jogging in a tracksuit': ('Homme faisant un jogging en survêtement', 'رجل يهرول ببدلة رياضية'),
    'Man in a gray jacket running in a field': ('Homme en veste grise courant dans un champ', 'رجل بسترة رمادية يجري في حقل'),
    'Man in a black jacket running on grass': ('Homme en veste noire courant sur l’herbe', 'رجل بسترة سوداء يجري على العشب'),
    'Man in a hooded jacket on a blue path': ('Homme en veste à capuche sur un chemin bleu', 'رجل بسترة ذات قبعة على ممر أزرق'),
    'Man in a cap and fleece outdoors': ('Homme en casquette et polaire en plein air', 'رجل بقبعة وصوف في الهواء الطلق'),
    'Man running on a mountain trail': ('Homme courant sur un sentier de montagne', 'رجل يجري على مسار جبلي'),
}


def fill(obj, values):
    """Set each empty field; return True if something changed."""
    changed = [field for field, value in values.items() if not getattr(obj, field)]
    for field in changed:
        setattr(obj, field, values[field])
    if changed:
        obj.save(update_fields=changed)
    return bool(changed)


class Command(BaseCommand):
    help = 'Add French and Arabic texts to the sample catalog (never overwrites).'

    def handle(self, *args, **options):
        updated = 0
        for name, (name_fr, name_ar, desc_fr, desc_ar) in CATEGORIES.items():
            for obj in Category.objects.filter(name_en=name):
                updated += fill(obj, {'name_fr': name_fr, 'name_ar': name_ar,
                                      'description_fr': desc_fr, 'description_ar': desc_ar})
        for name, (name_fr, name_ar) in COLORS.items():
            for obj in Color.objects.filter(name_en=name):
                updated += fill(obj, {'name_fr': name_fr, 'name_ar': name_ar})
        for name, (name_fr, name_ar, desc_fr, desc_ar) in PRODUCTS.items():
            for obj in Product.objects.filter(name_en=name):
                updated += fill(obj, {'name_fr': name_fr, 'name_ar': name_ar,
                                      'description_fr': desc_fr, 'description_ar': desc_ar})
        for text, (text_fr, text_ar) in PHOTO_TEXTS.items():
            for obj in ProductImage.objects.filter(alt_text_en=text):
                updated += fill(obj, {'alt_text_fr': text_fr, 'alt_text_ar': text_ar})
        self.stdout.write(self.style.SUCCESS(f'Translations added to {updated} rows.'))
