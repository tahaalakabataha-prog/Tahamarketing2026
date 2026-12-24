def build_marketing_draft(product: str, audience: str = "") -> dict:
    product = " ".join(product.split()).strip()
    if not product:
        raise ValueError("Product is required")
    audience = " ".join(audience.split()).strip() or "الشركات والمؤسسات التي تحتاج هدايا دعائية مخصصة"
    return {
        "product": product, "audience": audience,
        "title": f"{product} يحمل اسم علامتك",
        "slogan": "تفاصيل تحمل هويتك",
        "details": f"قدّم {product} بصورة تعكس هوية منشأتك. تواصل معنا لمناقشة التخصيص والكمية المناسبة وطلب عرض سعر.",
        "channel": "واتساب والتواصل المباشر مع مسؤولي المشتريات",
        "design": f"صورة واضحة لـ {product}، مساحة للشعار، عنوان مختصر، ودعوة لطلب عرض سعر. استخدم ألوان الهوية المعتمدة.",
        "next_step": "جهّز نموذجًا بصريًا وحدد الكمية والخيارات والتكلفة قبل إرسال العرض.",
        "notice": "مسودة أولية قابلة للمراجعة؛ لا تتضمن سعرًا أو خصمًا أو ادعاءً غير مؤكد."
    }
