from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test

from church_management_system.accounts.models import CustomUser
from members.models import ChurchMember
from church_management_system.accounts.decorators import church_member_required
from finance.models import Tithe  # 👈 ili member_tithes_view iweze kutumia Tithe


# ✅ Helper function to allow only church members
def is_church_member(user):
    return user.is_authenticated and user.user_type == 'CHURCH_MEMBER'

# churchmember/views.py

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render, get_object_or_404
from django.utils.timezone import localtime, now

from members.models import ChurchMember


def _calculate_age(dob):
    if not dob:
        return "----"
    today = date.today()
    years = today.year - dob.year - (
        (today.month, today.day) < (dob.month, dob.day)
    )
    return f"{years} years old"


def _since_created(created):
    if not created:
        return "N/A"
    delta = now() - created
    if delta.days < 1:
        if delta.seconds < 60:
            return "Just now"
        if delta.seconds < 3600:
            return f"{delta.seconds // 60} minute(s) ago"
        return f"{delta.seconds // 3600} hour(s) ago"
    if delta.days == 1:
        return "1 day ago"
    if delta.days < 7:
        return f"{delta.days} day(s) ago"
    if delta.days < 30:
        return f"{delta.days // 7} week(s) ago"
    if delta.days < 365:
        return f"{delta.days // 30} month(s) ago"
    return f"{delta.days // 365} year(s) ago"


@login_required(login_url="login")
def logged_member_details(request):
    """
    Details za member aliye-log-in mwenyewe (akaunti ya kawaida).
    HAPA TUNATUMIA:
      - member.cell
      - member.cell.outstation
    SIYO 'community' tena.
    """
    user = request.user

    # Hakikisha akaunti imefunganishwa na ChurchMember
    church_member = getattr(user, "church_member", None)
    if not church_member:
        messages.error(
            request,
            "Your account is not linked to a church member record. "
            "Please contact the parish office for assistance.",
        )
        # unaweza kubadilisha redirect hii kama unataka
        return redirect("member_dashboard")

    since_created = _since_created(church_member.date_created)
    age_text = _calculate_age(church_member.date_of_birth)

    # helpers za YES/NO
    def yes_no(v: bool) -> str:
        return "✅" if bool(v) else "❌"

    def yes_no_tri(v) -> str:
        if v is True:
            return "✅ Yes"
        if v is False:
            return "❌ No"
        return "----"

    # Cell + Outstation (badala ya community/zone)
    if church_member.cell:
        cell_display = f"{church_member.cell.name} ({church_member.cell.outstation.name})"
    else:
        cell_display = "----"

    details = {
        "👤 Full Name": church_member.full_name,
        "🆔 Member ID": church_member.member_id or "----",
        "🎂 Date of Birth": (
            church_member.date_of_birth.strftime("%d %B, %Y")
            if church_member.date_of_birth
            else "----"
        ),
        "🔢 Age": age_text,
        "⚥ Gender": church_member.gender or "----",
        "📞 Phone Number": church_member.phone_number or "----",
        "📧 Email": church_member.email or "----",
        "🏠 Address (Street)": church_member.address or "----",
        "🏘️ Cell & Outstation": cell_display,
        "🔘 Status": {
            "Active": "✅ Active",
            "Pending": "⏳ Pending",
            "Inactive": "❌ Inactive",
        }.get(church_member.status, "❓ Unknown"),
        "📅 Date Created": (
            f"{localtime(church_member.date_created).strftime('%d %B, %Y %I:%M %p')} "
            f"({since_created})"
            if church_member.date_created
            else "----"
        ),
        # Sacraments
        "🌊 Baptized": yes_no(church_member.is_baptised),
        "🗓️ Date of Baptism": (
            church_member.date_of_baptism.strftime("%d %B, %Y")
            if church_member.date_of_baptism
            else "----"
        ),
        "🕊️ Confirmed": yes_no(church_member.is_confirmed),
        "🗓️ Date of Confirmation": (
            church_member.date_confirmed.strftime("%d %B, %Y")
            if church_member.date_confirmed
            else "----"
        ),
        "🍞 Receives Holy Communion": yes_no_tri(
            church_member.receives_holy_communion
        ),
        # Marriage
        "💍 Marital Status": church_member.marital_status or "----",
        "🗓️ Date of Marriage": (
            church_member.date_of_marriage.strftime("%d %B, %Y")
            if church_member.date_of_marriage
            else "----"
        ),
        # Emergency
        "📛 Emergency Contact Name": church_member.emergency_contact_name or "----",
        "📞 Emergency Contact Phone": church_member.emergency_contact_phone or "----",
    }

    documents = {
        "📜 Baptism Certificate": (
            church_member.baptism_certificate.url
            if church_member.baptism_certificate
            else None
        ),
        "🕊️ Confirmation Certificate": (
            church_member.confirmation_certificate.url
            if church_member.confirmation_certificate
            else None
        ),
        "📸 Passport": (
            church_member.passport.url if church_member.passport else None
        ),
    }

    return render(
        request,
        "churchmember/logged_member_details.html",
        {
            "church_member": church_member,
            "details": details,
            "documents": documents,
        },
    )




from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from news.forms import NewsForm
from news.models import News, NewsMedia

def is_church_member(user):
    """
    Helper function to check if the user is a church member.
    """
    return user.is_authenticated and user.user_type == 'CHURCH_MEMBER'

@login_required
@user_passes_test(is_church_member)
def member_create_news_view(request, pk=None):
    """
    View to create or update a news post with multiple media uploads.
    Only accessible to church members.
    """
    news = None
    if pk:
        news = get_object_or_404(News, pk=pk)  # Get existing news for updating

    if request.method == "POST":
        form = NewsForm(request.POST, instance=news)
        media_types = request.POST.getlist('media_type')
        media_files = request.FILES.getlist('file')

        if form.is_valid():
            news = form.save()  # Save or update news post

            # If updating, delete old media
            if pk:
                news.media.all().delete()

            # Save multiple media files
            for media_type, media_file in zip(media_types, media_files):
                if media_type and media_file:
                    NewsMedia.objects.create(news=news, media_type=media_type, file=media_file)

            if pk:
                messages.success(request, "✅ News post updated successfully!")
            else:
                messages.success(request, "✅ News post created successfully!")

            return redirect("member_news_list")  # Redirect to news list after saving
        else:
            messages.error(request, "❌ Please correct the errors in the form.")

    else:
        form = NewsForm(instance=news)  # Pre-fill form if updating

    return render(request, "churchmember/member_create_news.html", {"form": form, "news": news})

from django.shortcuts import render, get_object_or_404
from django.utils.timezone import now
from django.contrib.auth.decorators import login_required, user_passes_test
from datetime import timedelta
from news.models import News

# ✅ Helper function to allow only church members
def is_church_member(user):
    return user.is_authenticated and user.user_type == 'CHURCH_MEMBER'

# 🕰️ Time calculation helper
def calculate_time_since(created_at):
    delta = now() - created_at

    if delta < timedelta(minutes=1):
        return "Just now"
    elif delta < timedelta(hours=1):
        minutes = delta.seconds // 60
        return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
    elif delta < timedelta(days=1):
        hours = delta.seconds // 3600
        return f"{hours} hour{'s' if hours > 1 else ''} ago"
    elif delta < timedelta(weeks=1):
        days = delta.days
        return f"{days} day{'s' if days > 1 else ''} ago"
    elif delta < timedelta(days=30):
        weeks = delta.days // 7
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    elif delta < timedelta(days=365):
        months = delta.days // 30
        return f"{months} month{'s' if months > 1 else ''} ago"
    else:
        years = delta.days // 365
        return f"{years} year{'s' if years > 1 else ''} ago"

# 📋 View: Member News List (Restricted to Church Members)
@login_required
@user_passes_test(is_church_member)
def member_news_list_view(request):
    news_list = News.objects.all()

    # Add "time since created" for each news item
    for news in news_list:
        news.time_since_created = calculate_time_since(news.created_at)

    return render(request, "churchmember/member_news_list.html", {"news_list": news_list})

# 📄 View: Member News Detail (Restricted to Church Members)
@login_required
@user_passes_test(is_church_member)
def member_news_detail_view(request, pk):
    news = get_object_or_404(News, pk=pk)
    news.time_since_created = calculate_time_since(news.created_at)

    # Separate media types
    images = news.media.filter(media_type='image')
    videos = news.media.filter(media_type='video')
    documents = news.media.filter(media_type='document')

    return render(request, "churchmember/member_news_detail.html", {
        "news": news,
        "images": images,
        "videos": videos,
        "documents": documents,
    })


from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from news.models import News, NewsMedia

# ✅ Helper function to allow only church members
def is_church_member(user):
    return user.is_authenticated and user.user_type == 'CHURCH_MEMBER'

# 🗑️ View: Member Delete News (Restricted to Church Members)
@login_required
@user_passes_test(is_church_member)
def member_delete_news_view(request, pk):
    """
    View to delete a news article and all associated media.
    Only accessible to logged-in church members.
    """
    news = get_object_or_404(News, pk=pk)

    if request.method == "POST":
        # Delete all associated media files
        news.media.all().delete()
        
        # Delete the news post
        news.delete()

        messages.success(request, "🗑️ News post and all associated media deleted successfully!")
        return redirect("member_news_list")

    return render(request, "churchmember/member_delete_news.html", {"news": news})


from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test
from notifications.models import Notification

# ✅ Helper function to allow only church members
def is_church_member(user):
    return user.is_authenticated and user.user_type == 'CHURCH_MEMBER'

@login_required
@user_passes_test(is_church_member)
def member_notifications_view(request):
    """
    View to retrieve all notifications for the logged-in church member.
    Automatically marks all unread notifications as read when accessed.
    """
    user = request.user
    church_member = user.church_member

    # ✅ Get notifications for the logged-in church member only
    notifications = Notification.objects.filter(church_member=church_member).order_by('-created_at')

    # ✅ Mark unread notifications (for this member only) as read
    notifications.filter(is_read=False).update(is_read=True)

    return render(request, "churchmember/member_notifications.html", {
        "notifications": notifications,
    })


from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test

# ✅ Helper function to allow only church members
def is_church_member(user):
    return user.is_authenticated and user.user_type == 'CHURCH_MEMBER'

@login_required
@user_passes_test(is_church_member)
def member_tithes_view(request):
    """
    View to retrieve all tithes for the logged-in church member.
    """
    user = request.user
    church_member = user.church_member

    # Get all tithes for the logged-in church member
    tithes = Tithe.objects.filter(member=church_member).order_by('-date_given')

    return render(request, "churchmember/member_tithes.html", {
        "tithes": tithes,
    })

from django.shortcuts import render
from django.contrib.auth.decorators import login_required

@login_required
@church_member_required
def chatbot_view(request):
    user = request.user

    # Predefined questions and answers
    faq = {
        "How can I see my details?": "You can see your details by simply pressing the dashboard details box, or using the sidebar by pressing the toggle button and then pressing the details button, or using the arrow icon located at the bottom right-hand side of your viewport by pressing it and then selecting the details button.",
        "How can I see the posts?": "You can see and create the posts by just simply pressing the Posts box in your dashboard, or pressing the toggle button of the sidebar located at the top-left-hand side then press the posts button, or using the bottom bar by pressing the arrow icon located at the bottom right-hand side then pressing the posts button.",
        "How can I see the notifications?": "You can see the notifications by pressing the notifications button on your dashboard, the sidebar toggle button, or the bottom bar arrow icon.",
        "How can I see my tithe history?": "You can see your tithe history by pressing the tithe history button on your dashboard, the sidebar toggle button, or the bottom bar arrow icon.",
        "How can I create my posts?": "You can create posts by going to the posts list and then pressing the create new post button. You will visit the page for creating a post. Note that you cannot update or delete your post. Make sure your posts are related to religious matters.",
        "How can I get more support?": "You can get more support by contacting the church directly via email at <a href='mailto:kigangomkwawa123@gmail.com'>kigangomkwawa123@gmail.com</a> or by calling <a href='tel:+255767972343'>+255767972343</a>.",
        "Where can I get services like this?": "You can get services like this by contacting Kizitasoft Company Limited at <a href='tel:+255762023662'>+255762023662</a>, <a href='tel:+255741943155'>+255741943155</a>, or <a href='tel:+255763968849'>+255763968849</a>. You can also reach them via email at <a href='mailto:kizitasoft805@gmail.com'>kizitasoft805@gmail.com</a> or <a href='mailto:kizitasoft@gmail.com'>kizitasoft@gmail.com</a>."
    }

    context = {
        "user": user,
        "faq": faq
    }
    return render(request, "churchmember/chatbot.html", context)


from django.shortcuts import render
from django.contrib.auth.decorators import login_required

def public_chatbot_view(request):

    # Predefined questions and answers
    faq = {
        "How can i request an account?": "You can request an account by simply pressing the request account button of the button located at the bottom right hand side of the viewport, make sure you rember your member id which is sent as a message when you are registered in the application or if you dont rember you can ask the admin or the chairman of the church, then in the page to request the account you will be asked to einter your id if it is valid then you will enter your prefference username, and password to get your account.",
        "How can I see the posts?": "You can see and create the posts by just using the bottom bar by pressing the arrow icon located at the bottom right-hand side then pressing the posts button.",
        "How can I recorver the forgiten username & password?": "You can get the new username and password by going to the forgot password, then in the page you will be asked to enter the new username, the new password and confirm the new password, then these will be your new username and new password that you can use to loggin.",
        "How can i see the church in the map & my location?": "You can see the church location and your location by pressing the arrow icon at the bottom of the viewport then press view in map button then you will see the church in the map, and if want to know your location then you will see by pressing the location red icon then your location will be shown",
        "How can I see and create my comments and likes?": "You can create the comments & likes of the posts by pressing the message icon of the given post then the comment section will come, and if you want to like then you can just press the like heart icon then your like will be saved and conted.",
        "How can I get more support?": "You can get more support by contacting the church directly via email at <a href='mailto:kigangomkwawa123@gmail.com'>kigangomkwawa123@gmail.com</a> or by calling <a href='tel:+255767972343'>+255767972343</a>.",
        "Where can I get services like this?": "You can get services like this by contacting Kizitasoft Company Limited at <a href='tel:+255762023662'>+255762023662</a>, <a href='tel:+255741943155'>+255741943155</a>, or <a href='tel:+255763968849'>+255763968849</a>. You can also reach them via email at <a href='mailto:kizitasoft805@gmail.com'>kizitasoft805@gmail.com</a> or <a href='mailto:kizitasoft@gmail.com'>kizitasoft@gmail.com</a>."
    }

    context = {
        "faq": faq
    }
    return render(request, "churchmember/public_chatbot.html", context)

from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from church_management_system.accounts.decorators import admin_required

@login_required
@admin_required  # 🔒 Requires authentication
def admin_chatbot_view(request):
    """
    🤖 Admin Chatbot View for Quick FAQs

    - Provides instant responses to common admin queries.
    - Ensures secure access with login required.
    - Supports clickable links for easy contact.
    """
    print("🤖 Loading Admin Chatbot...")

    # Predefined FAQs (Frequently Asked Questions)
    faq = {
        "How can I register a church member?": (
            "You can register a member by going to the Member List page. "
            "Click on the Members box from your dashboard (Admin/Superuser), "
            "or use the toggle button (three bars icon) to access Members. "
            "Then click 'Create New Member' and fill out the form."
        ),
        "How can I register leaders?": (
            "Go to the Leaders page and click 'Create New Leader'. "
            "Fill in the leader's credentials and save."
        ),
        "How can I send messages and notifications to church members?": (
            "Navigate to the Notifications page and click 'Send SMS & Notification'. "
            "Fill in the title, message, select recipients, and send."
        ),
        "How can I create the church location on the map?": (
            "Go to Settings > Church Location. Click the '+' icon to open the map. "
            "Select the location, and the latitude/longitude will be saved automatically."
        ),
        "What is Finance specialized with?": (
            "Finance manages all aspects related to the church's income and financial records."
        ),
        "Am I required to update settings all the time?": (
            "No, only when necessary. For example, update the current year when a new year starts."
        ),
        "What is Sacraments based on?": (
            "Sacraments manage records for Baptism, First Communion, Confirmation, and Marriage."
        ),
        "What rules should I follow when registering a church member?": (
            "Ensure logical consistency: "
            "- A member with First Communion must be baptized. "
            "- A married member should be confirmed and have received sacraments in sequence."
        ),
        "What if I make mistakes when registering or saving data?": (
            "You can correct mistakes by clicking the 'Edit' (pencil) icon, "
            "making changes, and saving the update."
        ),
        "What do the Eye, Pencil, and Trash icons mean?": (
            "👁️ Eye: View details\n"
            "✏️ Pencil: Edit/Update\n"
            "🗑️ Trash: Delete the record"
        ),
        "How can I get more support?": (
            "📧 Email: <a href='mailto:kigangomkwawa123@gmail.com'>kigangomkwawa123@gmail.com</a><br>"
            "📞 Call: <a href='tel:+255767972343'>+255767972343</a>"
        ),
        "Where can I get services like this?": (
            "Contact Kizita Soft Limited:<br>"
            "📞 <a href='tel:+255762023662'>+255762023662</a>, "
            "<a href='tel:+255741943155'>+255741943155</a>, "
            "<a href='tel:+255763968849'>+255763968849</a><br>"
            "📧 Email: <a href='mailto:kizitasoft805@gmail.com'>kizitasoft805@gmail.com</a>, "
            "<a href='mailto:kizitasoft@gmail.com'>kizitasoft@gmail.com</a>"
        )
    }

    print(f"✅ Loaded {len(faq)} FAQ entries.")

    context = {
        "faq": faq
    }
    return render(request, "churchmember/admin_chatbot.html", context)


from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from church_management_system.accounts.decorators import admin_required

@login_required
def secretary_chatbot_view(request):
    """
    🤖 Admin Chatbot View for Quick FAQs

    - Provides instant responses to common admin queries.
    - Ensures secure access with login required.
    - Supports clickable links for easy contact.
    """
    print("🤖 Loading Admin Chatbot...")

    # Predefined FAQs (Frequently Asked Questions)
    faq = {
        "How can I register a church member?": (
            "You can register a member by going to the Member List page. "
            "Click on the Members box from your dashboard (Admin/Superuser), "
            "or use the toggle button (three bars icon) to access Members. "
            "Then click 'Create New Member' and fill out the form."
        ),
        "How can I register leaders?": (
            "Go to the Leaders page and click 'Create New Leader'. "
            "Fill in the leader's credentials and save."
        ),
        "How can I send messages and notifications to church members?": (
            "Navigate to the Notifications page and click 'Send SMS & Notification'. "
            "Fill in the title, message, select recipients, and send."
        ),
        "How can I create the church location on the map?": (
            "Go to Settings > Church Location. Click the '+' icon to open the map. "
            "Select the location, and the latitude/longitude will be saved automatically."
        ),
        "What is Finance specialized with?": (
            "Finance manages all aspects related to the church's income and financial records."
        ),
        "Am I required to update settings all the time?": (
            "No, only when necessary. For example, update the current year when a new year starts."
        ),
        "What is Sacraments based on?": (
            "Sacraments manage records for Baptism, First Communion, Confirmation, and Marriage."
        ),
        "What rules should I follow when registering a church member?": (
            "Ensure logical consistency: "
            "- A member with First Communion must be baptized. "
            "- A married member should be confirmed and have received sacraments in sequence."
        ),
        "What if I make mistakes when registering or saving data?": (
            "You can correct mistakes by clicking the 'Edit' (pencil) icon, "
            "making changes, and saving the update."
        ),
        "What do the Eye, Pencil, and Trash icons mean?": (
            "👁️ Eye: View details\n"
            "✏️ Pencil: Edit/Update\n"
            "🗑️ Trash: Delete the record"
        ),
        "How can I get more support?": (
            "📧 Email: <a href='mailto:kigangomkwawa123@gmail.com'>kigangomkwawa123@gmail.com</a><br>"
            "📞 Call: <a href='tel:+255767972343'>+255767972343</a>"
        ),
        "Where can I get services like this?": (
            "Contact Kizita Soft Limited:<br>"
            "📞 <a href='tel:+255762023662'>+255762023662</a>, "
            "<a href='tel:+255741943155'>+255741943155</a>, "
            "<a href='tel:+255763968849'>+255763968849</a><br>"
            "📧 Email: <a href='mailto:kizitasoft805@gmail.com'>kizitasoft805@gmail.com</a>, "
            "<a href='mailto:kizitasoft@gmail.com'>kizitasoft@gmail.com</a>"
        )
    }

    print(f"✅ Loaded {len(faq)} FAQ entries.")

    context = {
        "faq": faq
    }
    return render(request, "secretary/churchmember/chatbot.html", context)


from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from church_management_system.accounts.decorators import admin_required

@login_required
def accountant_chatbot_view(request):
    """
    🤖 Admin Chatbot View for Quick FAQs

    - Provides instant responses to common admin queries.
    - Ensures secure access with login required.
    - Supports clickable links for easy contact.
    """
    print("🤖 Loading Admin Chatbot...")

    # Predefined FAQs (Frequently Asked Questions)
    faq = {
        "How can I register a church member?": (
            "You can register a member by going to the Member List page. "
            "Click on the Members box from your dashboard (Admin/Superuser), "
            "or use the toggle button (three bars icon) to access Members. "
            "Then click 'Create New Member' and fill out the form."
        ),
        "How can I register leaders?": (
            "Go to the Leaders page and click 'Create New Leader'. "
            "Fill in the leader's credentials and save."
        ),
        "How can I send messages and notifications to church members?": (
            "Navigate to the Notifications page and click 'Send SMS & Notification'. "
            "Fill in the title, message, select recipients, and send."
        ),
        "How can I create the church location on the map?": (
            "Go to Settings > Church Location. Click the '+' icon to open the map. "
            "Select the location, and the latitude/longitude will be saved automatically."
        ),
        "What is Finance specialized with?": (
            "Finance manages all aspects related to the church's income and financial records."
        ),
        "Am I required to update settings all the time?": (
            "No, only when necessary. For example, update the current year when a new year starts."
        ),
        "What is Sacraments based on?": (
            "Sacraments manage records for Baptism, First Communion, Confirmation, and Marriage."
        ),
        "What rules should I follow when registering a church member?": (
            "Ensure logical consistency: "
            "- A member with First Communion must be baptized. "
            "- A married member should be confirmed and have received sacraments in sequence."
        ),
        "What if I make mistakes when registering or saving data?": (
            "You can correct mistakes by clicking the 'Edit' (pencil) icon, "
            "making changes, and saving the update."
        ),
        "What do the Eye, Pencil, and Trash icons mean?": (
            "👁️ Eye: View details\n"
            "✏️ Pencil: Edit/Update\n"
            "🗑️ Trash: Delete the record"
        ),
        "How can I get more support?": (
            "📧 Email: <a href='mailto:kigangomkwawa123@gmail.com'>kigangomkwawa123@gmail.com</a><br>"
            "📞 Call: <a href='tel:+255767972343'>+255767972343</a>"
        ),
        "Where can I get services like this?": (
            "Contact Kizita Soft Limited:<br>"
            "📞 <a href='tel:+255762023662'>+255762023662</a>, "
            "<a href='tel:+255741943155'>+255741943155</a>, "
            "<a href='tel:+255763968849'>+255763968849</a><br>"
            "📧 Email: <a href='mailto:kizitasoft805@gmail.com'>kizitasoft805@gmail.com</a>, "
            "<a href='mailto:kizitasoft@gmail.com'>kizitasoft@gmail.com</a>"
        )
    }

    print(f"✅ Loaded {len(faq)} FAQ entries.")

    context = {
        "faq": faq
    }
    return render(request, "accountant/churchmember/chatbot.html", context)


# finance/views.py

from django.shortcuts import render, redirect
from django.contrib import messages
from django.utils.timezone import now
from django.contrib.auth.decorators import login_required
from church_management_system.accounts.models import CustomUser
from members.models import ChurchMember
from .forms import MemberPledgeForm

@login_required
@church_member_required
def member_pledge_create_view(request):
    """
    Allows a logged-in CHURCH_MEMBER to create a pledge for themselves.
    """
    church_member = getattr(request.user, "church_member", None)

    if not church_member:
        messages.error(
            request,
            "Your account is not linked to a church member record. Please contact the church office."
        )
        return redirect("member_dashboard")

    if request.method == "POST":
        form = MemberPledgeForm(request.POST, member=church_member)
        if form.is_valid():
            form.save()
            messages.success(request, "Pledge successfully recorded!")
            return redirect("member_pledge_list")
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = MemberPledgeForm(member=church_member)

    context = {
        "form": form,
        "church_member": church_member,  # So we can display name/phone/address
    }
    return render(request, "churchmember/member_pledge_form.html", context)


from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from finance.models import Pledge
from settings.models import Year
from church_management_system.accounts.models import CustomUser

@login_required
@church_member_required
def member_pledge_list_view(request):
    """
    Lists all pledges for the currently logged-in church member.
    Includes additional context (all_years, months_list, current_year_val)
    needed for filtering in the template.
    """
    church_member = getattr(request.user, "church_member", None)

    if not church_member:
        messages.error(
            request,
            "Your account is not linked to a church member record. Please contact the church office."
        )
        return redirect("member_dashboard")

    pledges = (
        Pledge.objects
        .filter(member=church_member)
        .select_related("member", "year")
        .order_by("-date_given", "-date_created")
    )

    all_years = Year.objects.all().order_by("year")

    months_list = [
        label for value, label in Pledge.MONTH_CHOICES
    ]

    current_year_obj = Year.objects.filter(is_current=True).first()
    current_year_val = str(current_year_obj.year) if current_year_obj else ""

    context = {
        "church_member": church_member,
        "pledges": pledges,
        "all_years": all_years,
        "months_list": months_list,
        "current_year_val": current_year_val,
    }
    return render(request, "churchmember/member_pledge_list.html", context)
