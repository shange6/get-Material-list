import sys
import ezdxf
from ezdxf.addons import odafc

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.11.dwg")
print("dxf encoding:", doc.filename, doc.header.get("$DWGCODEPAGE", "None"))

for ins in doc.modelspace().query("INSERT"):
    for attr in ins.attribs:
        if attr.dxf.tag in ("名称", "零件名称"):
            val = attr.dxf.text
            print(f"tag: {repr(attr.dxf.tag)}, val: {repr(val)}")
            # Test different encodings
            for enc in ['latin1', 'utf-8', 'cp1252']:
                try:
                    b = val.encode(enc)
                    print(f"  encode({enc}) -> {b}")
                    for dec in ['gbk', 'utf-8']:
                        try:
                            s = b.decode(dec)
                            print(f"    decode({dec}) -> {repr(s)}")
                        except Exception:
                            pass
                except Exception:
                    pass
