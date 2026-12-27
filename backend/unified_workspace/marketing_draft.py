from unified_workspace.shop_knowledge import SHOP, classify_product

def build_marketing_draft(product: str, audience: str = "") -> dict:
    product = " ".join(product.split()).strip()
    if not product:
        raise ValueError("Product is required")
    profile = classify_product(product)
    audience = " ".join(audience.split()).strip() or profile["audience"]
    b2b = any(word in audience for word in ("شركات", "الشركات", "مؤسسات", "المؤسسات"))
    title = f"{product} يحمل اسم علامتك" if b2b else f"{product} بلمستك الخاصة"
    slogan = "تفاصيل تحمل هويتك" if b2b else "هدية بتفاصيلك أنت"
    details = (f"قدّم {product} بصورة تعكس هوية منشأتك. تواصل معنا لمناقشة التخصيص والكمية المناسبة وطلب عرض سعر."
               if b2b else f"اختر {product} بلمستك الخاصة. تواصل معنا لمناقشة خيارات التخصيص والتفاصيل المناسبة.")
    channels = profile["channels"] if not b2b else ["واتساب الأعمال", "التواصل المباشر مع مسؤولي المشتريات"]
    return {
        "product": product, "audience": audience, "category": profile["category"],
        "title": title, "slogan": slogan, "details": details,
        "angle": profile["angle"], "channel": "، ".join(channels),
        "design": f'{profile["visual"]}، عنوان مختصر، ودعوة للتواصل. استخدم البنفسجي والفوشيا والأبيض مع الحفاظ على صورة المنتج الحقيقية.',
        "next_step": f'تحقق من: {profile["check"]}، ثم جهز نموذجًا وعرضًا مناسبًا.',
        "sales_message": f"مرحبًا، نقدم خيارات تخصيص لـ {product}. ما الكمية والتفاصيل التي تحتاجونها؟",
        "business": SHOP["name"], "location": SHOP["location"],
        "notice": "مسودة مبنية على معرفة أولية بالمحل؛ لا تتضمن سعرًا أو خصمًا أو مواصفات غير مؤكدة، وليست بحثًا سوقيًا حيًا."
    }
