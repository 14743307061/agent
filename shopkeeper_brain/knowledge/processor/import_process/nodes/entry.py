# knowledge/processor/import_process/nodes/entry_node.py

"""
入口节点

检测文件类型并设置处理标志
"""

import json
from pathlib import Path
from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.state import ImportGraphState
from knowledge.processor.import_process.exceptions import ValidationError


class EntryNode(BaseNode):
    name="entry"
    def process(self,state:ImportGraphState)->ImportGraphState:
        self.log_step("Step1","[获取文件路径]")
        file_dir=state.get("file_dir")
        import_file_path=state.get("import_file_path")
        self.log_step("Step2","[检测文件路径]")
        if not file_dir or not import_file_path:
            raise ValidationError("文件目录或者文件不存在", self.name)
        path=Path(import_file_path)
        suffix=path.suffix.lower()
        if suffix==".pdf":
            state["is_pdf_read_enabled"]=True
        elif suffix==".md":
            state["is_md_read_enabled"]=True
        else:
            self.logger.debug(f"不支持的文件类型:{suffix}")
            raise ValidationError(f"不支持的文件类型:{suffix}")
        file_title=path.stem
        state["file_title"]=file_title
        return state


if __name__ == "__main__":
    setup_logging()
    test_entry_state={
        "file_dir":r"C:\agent\尚硅谷\11.项目掌柜智库\3.代码\初始化\shopkeeper_brain\knowledge\processor\import_process\temp_dir",
        "import_file_path":r"C:\agent\尚硅谷\11.项目掌柜智库\3.代码\初始化\shopkeeper_brain\knowledge\processor\import_process\temp_dir\万用表RS-12的使用.pdf"

    }
    entry_node=EntryNode()
    processed_state=entry_node(test_entry_state)
    print(json.dumps(processed_state,indent=4,ensure_ascii=False))
