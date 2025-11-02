import re
from PIL import Image
import pytesseract
from typing import Dict, Optional


class YandexProOCR:
    """Класс для обработки скриншотов Яндекс Про"""
    
    @staticmethod
    def extract_data_from_screenshot(image_path: str) -> Dict[str, float]:
        """
        Извлекает данные из скриншота Яндекс Про
        
        Args:
            image_path: путь к изображению
            
        Returns:
            Словарь с данными: cash (наличные), cashless (безнал), tips (чаевые)
        """
        try:
            # Открываем изображение
            image = Image.open(image_path)
            
            # Распознаем текст
            text = pytesseract.image_to_string(image, lang='rus')
            
            # Ищем суммы
            result = {
                'cash': 0.0,
                'cashless': 0.0,
                'tips': 0.0
            }
            
            # Паттерны для поиска сумм
            # Наличными: ищем строку с "Наличными" и числом
            cash_patterns = [
                r'Наличными[:\s]+(\d+[,.]?\d*)',
                r'Нал[:\s]+(\d+[,.]?\d*)',
            ]
            
            # Безналичными: ищем строку с "Безналичными", "Безнал" или "Картой"
            cashless_patterns = [
                r'Безналичными[:\s]+(\d+[,.]?\d*)',
                r'Безнал[:\s]+(\d+[,.]?\d*)',
                r'Картой[:\s]+(\d+[,.]?\d*)',
            ]
            
            # Чаевые
            tips_patterns = [
                r'Чаевые[:\s]+(\d+[,.]?\d*)',
                r'Чай[:\s]+(\d+[,.]?\d*)',
            ]
            
            # Извлекаем наличные
            for pattern in cash_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    result['cash'] = float(match.group(1).replace(',', '.'))
                    break
            
            # Извлекаем безналичные
            for pattern in cashless_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    result['cashless'] = float(match.group(1).replace(',', '.'))
                    break
            
            # Извлекаем чаевые
            for pattern in tips_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    result['tips'] = float(match.group(1).replace(',', '.'))
                    break
            
            # Если не удалось найти конкретные поля, ищем все числа
            if result['cash'] == 0 and result['cashless'] == 0:
                # Ищем все суммы в формате XX,XX или XX.XX BYN
                all_amounts = re.findall(r'(\d+[,.]?\d*)\s*BYN', text)
                if len(all_amounts) >= 2:
                    # Предполагаем, что первое число - Картой, второе - Наличными
                    result['cashless'] = float(all_amounts[0].replace(',', '.'))
                    result['cash'] = float(all_amounts[1].replace(',', '.'))
                    if len(all_amounts) >= 3:
                        # Третье число может быть чаевыми
                        result['tips'] = float(all_amounts[2].replace(',', '.'))
            
            return result
            
        except Exception as e:
            print(f"Ошибка при обработке изображения: {e}")
            return {
                'cash': 0.0,
                'cashless': 0.0,
                'tips': 0.0
            }


class FuelReceiptOCR:
    """OCR для чеков АЗС (сумма к оплате)"""

    @staticmethod
    def extract_total_info(image_path: str) -> dict:
        """Возвращает словарь: {amount: float, multiple: bool}.
        multiple=True, если найдено больше одной кандидатной суммы на фото.
        Приоритет: 'Внесено наличными' > 'ИТОГО к оплате' > первая сумма с BYN.
        """
        try:
            image = Image.open(image_path)
            text = pytesseract.image_to_string(image, lang='rus')
            text_norm = text.replace('\n', ' ').replace('\r', ' ')

            # 1) Предпочитаем сумму, внесённую наличными (то, что вычитаем из нала)
            cash_paid_patterns = [
                r'Внесено\s*наличными[:\s]+(\d+[,.]?\d*)\s*BYN',
                r'Внесено[:\s]+наличными[:\s]+(\d+[,.]?\d*)\s*BYN',
                r'Наличными[:\s]+(\d+[,.]?\d*)\s*BYN',
            ]
            for p in cash_paid_patterns:
                m = re.search(p, text_norm, re.IGNORECASE)
                if m:
                    return {"amount": float(m.group(1).replace(',', '.')), "multiple": False}

            # 2) Ищем итог к оплате
            total_patterns = [
                r'ИТОГО\s*К\s*ОПЛАТЕ[:\s]+(\d+[,.]?\d*)\s*BYN',
                r'ИТОГ\s*К\s*ОПЛАТЕ[:\s]+(\d+[,.]?\d*)\s*BYN',
                r'К\s*ОПЛАТЕ[:\s]+(\d+[,.]?\d*)\s*BYN',
                r'ИТОГО[:\s]+(\d+[,.]?\d*)\s*BYN',
                # Без указания BYN
                r'ИТОГО\s*К\s*ОПЛАТЕ[:\s]+(\d+[,.]?\d*)\b',
                r'К\s*ОПЛАТЕ[:\s]+(\d+[,.]?\d*)\b',
            ]

            candidates = []
            for p in total_patterns:
                for m in re.finditer(p, text_norm, re.IGNORECASE):
                    candidates.append(float(m.group(1).replace(',', '.')))

            # 3) Если нет ключевых слов, ищем все суммы с BYN
            if not candidates:
                for m in re.finditer(r'(\d+[,.]?\d*)\s*BYN', text_norm):
                    candidates.append(float(m.group(1).replace(',', '.')))

            candidates = [round(x, 2) for x in candidates]
            unique = sorted(set(candidates))
            if len(unique) == 1:
                return {"amount": float(unique[0]), "multiple": False}
            elif len(unique) > 1:
                # Несколько сумм на одном фото — считаем как неоднозначность
                return {"amount": 0.0, "multiple": True}
            else:
                return {"amount": 0.0, "multiple": False}
        except Exception as e:
            print(f"Ошибка OCR чека: {e}")
            return {"amount": 0.0, "multiple": False}

    @staticmethod
    def extract_total(image_path: str) -> float:
        info = FuelReceiptOCR.extract_total_info(image_path)
        return info.get("amount", 0.0)
    
    @staticmethod
    def manual_input_prompt() -> str:
        return "Не удалось распознать сумму. Введи её вручную (например: 14.76)" 
    
    @staticmethod
    def sum_hint(current: float) -> str:
        return f"Добавлено. Итого по заправкам: {current:.2f} BYN"
    
    @staticmethod
    def next_prompt() -> str:
        return "Пришли ещё чек или отправь ⏭ Пропустить, чтобы перейти дальше."

    @staticmethod
    def start_prompt() -> str:
        return (
            "⛽️ Пришли фото чека(ов) заправки или введи сумму вручную.\n"
            "Можно прикрепить несколько фото — я всё сложу. Когда закончишь, отправь ⏭ Пропустить."
        )
    
    @staticmethod
    def manual_input_prompt() -> str:
        return "Введи сумму заправки числом (например: 14.76)"
    
    @staticmethod
    def normalize_amount(text: str) -> float:
        return float(text.replace(',', '.'))
    
    @staticmethod
    def is_number(text: str) -> bool:
        try:
            float(text.replace(',', '.'))
            return True
        except Exception:
            return False
    
    @staticmethod
    def manual_input_prompt() -> str:
        return "Введи сумму заправки числом (например: 14.76)"
    
    @staticmethod
    def start_message() -> str:
        return (
            "⛽️ Пришли фото чека(ов) заправки или введи сумму вручную.\n"
            "Можно прикрепить несколько фото — я всё сложу. Когда закончишь, отправь ⏭ Пропустить."
        )
    
    @staticmethod
    def added_message(amount: float, total: float) -> str:
        return f"➕ {amount:.2f} BYN добавлено. Итого: {total:.2f} BYN"
    
    @staticmethod
    def fail_message() -> str:
        return "⚠️ Не удалось распознать сумму с чека. Пришли более чёткое фото или введи сумму вручную."
    

    @staticmethod
    def manual_input_prompt() -> str:
        return "Введи сумму заправки числом (например: 14.76)"
    
    @staticmethod
    def normalize(text: str) -> float:
        return float(text.replace(',', '.'))
    

    
    @staticmethod
    def manual_input_prompt_text() -> str:
        return "Введи сумму заправки числом (например: 14.76)"
    

    @staticmethod
    def normalize_text_amount(text: str) -> float:
        return float(text.replace(',', '.'))

    
    @staticmethod
    def try_parse_amount(text: str) -> float:
        try:
            return float(text.replace(',', '.'))
        except Exception:
            return -1.0
    
    @staticmethod
    def help_text() -> str:
        return (
            "Можно прислать несколько фото чеков — я просуммирую. Или введи сумму вручную."
        )

    @staticmethod
    def prompt_text() -> str:
        return (
            "⛽️ Пришли фото чека(ов) или введи сумму вручную. Когда закончишь — ⏭ Пропустить."
        )
    
    @staticmethod
    def added_text(amount: float, total: float) -> str:
        return f"➕ Добавлено {amount:.2f}. Итого по заправкам: {total:.2f}"
    
    @staticmethod
    def fail_text() -> str:
        return "⚠️ Не удалось распознать сумму. Введи её вручную."
    
    @staticmethod
    def finish_hint(total: float) -> str:
        return f"Итого по заправкам: {total:.2f}. Продолжаем."
    
    @staticmethod
    def is_amount(text: str) -> bool:
        try:
            float(text.replace(',', '.'))
            return True
        except Exception:
            return False
    

    @staticmethod
    def parse_amount(text: str) -> float:
        return float(text.replace(',', '.'))

    @staticmethod
    def instructions() -> str:
        return (
            "Пришли фото чеков по заправке (можно несколько) или введи сумму. Когда закончишь — ⏭ Пропустить."
        )
    

    @staticmethod
    def added(amount: float, total: float) -> str:
        return f"Добавлено {amount:.2f} BYN. Итого: {total:.2f} BYN"
    
    @staticmethod
    def not_recognized() -> str:
        return "Не удалось распознать сумму на фото. Введи её вручную."
    
    @staticmethod
    def finish(total: float) -> str:
        return f"Всего по заправкам: {total:.2f} BYN"

    @staticmethod
    def start_prompt_text() -> str:
        return (
            "⛽️ Пришли фото чека(ов) заправки или введи сумму вручную."
            " Можно отправить несколько фото — я все сложу. Когда закончишь — ⏭ Пропустить."
        )
    
    @staticmethod
    def parse_number(text: str) -> float:
        return float(text.replace(',', '.'))
    

    @staticmethod
    def manual_prompt() -> str:
        return "Введи сумму заправки числом (например: 14.76)"
    
    @staticmethod
    def added_summary(amount: float, total: float) -> str:
        return f"➕ {amount:.2f} BYN добавлено. Итого по заправкам: {total:.2f} BYN"
    
    @staticmethod
    def fail_message_text() -> str:
        return "⚠️ Не удалось распознать сумму. Пришли более чёткое фото или введи сумму вручную."

    @staticmethod
    def next_hint() -> str:
        return "Пришли ещё чек или отправь ⏭ Пропустить."
    
    @staticmethod
    def finalize_text(total: float) -> str:
        return f"Всего по заправкам: {total:.2f} BYN"

    @staticmethod
    def can_parse(text: str) -> bool:
        try:
            float(text.replace(',', '.'))
            return True
        except Exception:
            return False
    
    @staticmethod
    def to_float(text: str) -> float:
        return float(text.replace(',', '.'))
    
    @staticmethod
    def prompt() -> str:
        return (
            "⛽️ Пришли фото чека(ов) заправки или введи сумму вручную. Можно несколько фото. Когда закончишь — ⏭ Пропустить."
        )
    
    @staticmethod
    def added_ok(amount: float, total: float) -> str:
        return f"➕ {amount:.2f} добавлено. Итого: {total:.2f} BYN"
    
    @staticmethod
    def fail() -> str:
        return "⚠️ Не удалось распознать сумму на фото. Введи её вручную."
    

    @staticmethod
    def end_text(total: float) -> str:
        return f"Всего по заправкам: {total:.2f} BYN"
    
    @staticmethod
    def parse(text: str) -> float:
        return float(text.replace(',', '.'))
    

    @staticmethod
    def amount_from_text(text: str) -> Optional[float]:
        try:
            return float(text.replace(',', '.'))
        except Exception:
            return None
    
    @staticmethod
    def is_amount_text(text: str) -> bool:
        try:
            float(text.replace(',', '.'))
            return True
        except Exception:
            return False
    
    @staticmethod
    def prompt_initial() -> str:
        return (
            "⛽️ Пришли фото чека(ов) заправки или введи сумму вручную. Можно отправить несколько фото — я их сложу. Когда закончишь — ⏭ Пропустить."
        )
    

    @staticmethod
    def added_line(amount: float, total: float) -> str:
        return f"➕ {amount:.2f} BYN добавлено. Итого: {total:.2f} BYN"

    @staticmethod
    def fail_line() -> str:
        return "⚠️ Не удалось распознать сумму. Введи сумму вручную."


    @staticmethod
    def end_line(total: float) -> str:
        return f"Всего по заправкам: {total:.2f} BYN"        
    
    @staticmethod
    def manual_input() -> str:
        return "Введи сумму заправки числом (например: 14.76)"
    
    @staticmethod
    def parse_manual(text: str) -> float:
        return float(text.replace(',', '.'))


    @staticmethod
    def instruction() -> str:
        return (
            "⛽️ Пришли фото чека(ов) заправки или введи сумму вручную. Можно несколько фото. Когда закончишь — ⏭ Пропустить."
        )

    @staticmethod
    def added_summary_line(amount: float, total: float) -> str:
        return f"➕ {amount:.2f} BYN добавлено. Итого по заправкам: {total:.2f} BYN"

    @staticmethod
    def fail_summary_line() -> str:
        return "⚠️ Не удалось распознать сумму. Пришли чёткое фото или введи сумму вручную."
        """Возвращает текст подсказки для ручного ввода данных"""
        return (
            "⚠️ Не удалось автоматически распознать данные со скриншота.\\n\\n"
            "Введите данные вручную в формате:\\n"
            "Наличные Безнал Чаевые\\n\\n"
            "Например: 76 417 0"
        )
