# knowledge/processor/import_process/nodes/import_milvus_node.py  # 【第1行】文件头注释：标注源码路径（写的是 _node.py，实际文件名 import_milvus.py，仅注释不影响运行）
                                                                          # 【第2行】空行：分隔文件头与模块文档字符串
"""                                                                       # 【第3行】模块文档字符串开始
向量数据入库节点                                                           # 【第4行】模块说明标题：本文件负责把向量化后的切片写入 Milvus
                                                                          # 【第5行】空行：文档字符串段落分隔
采用门面+建造者设计模式：                                                   # 【第6行】说明使用的设计模式：门面 + 建造者
- 门面角色：ImportMilvusNode 节点的 process()                              # 【第7行】门面角色说明：主节点 process() 统一协调各步骤
- 建造者：_MilvusSchemaBuilder, _MilvusIndexBuilder, _MilvusInserter       # 【第8行】三个建造者说明：分别负责 Schema、索引、插入
"""                                                                       # 【第9行】模块文档字符串结束
                                                                          # 【第10行】空行：分隔文档字符串与导入区
import logging                                                            # 【第11行】导入日志模块，用于创建模块级 logger
from typing import Sequence, List, Any, Dict, Optional, Tuple             # 【第12行】导入类型标注工具，供字段规范和函数签名使用
from dataclasses import dataclass                                         # 【第13行】导入 dataclass 装饰器，用于定义不可变的字段规范类
from pymilvus import DataType, MilvusClient                               # 【第14行】导入 Milvus 字段类型枚举与客户端类型
from pymilvus.orm.schema import CollectionSchema                         # 【第15行】导入集合 Schema 类型，仅用于第 56 行返回值标注
                                                                          # 【第16行】空行：分隔第三方库与项目内部模块
from knowledge.processor.import_process.base import BaseNode, setup_logging  # 【第17行】导入节点基类与日志初始化函数
from knowledge.processor.import_process.state import ImportGraphState     # 【第18行】导入流程状态类型（TypedDict，本质是字典）
from knowledge.processor.import_process.exceptions import ValidationError  # 【第19行】导入参数校验异常
from knowledge.processor.import_process.config import get_config, ImportConfig  # 【第20行】导入配置单例获取函数与配置类
from knowledge.utils.milvus_util import get_milvus_client                 # 【第21行】导入 Milvus 客户端获取函数（内部委托 StorageClients）
                                                                          # 【第22行】空行：分隔导入区与模块级变量
logger = logging.getLogger(__name__)                                      # 【第23行】创建模块级日志器，名字是当前模块路径
                                                                          # 【第24行】空行：分隔日志器与分隔注释
                                                                          # 【第25行】空行：分隔
# ================================================================== #     # 【第26行】分隔线注释：标量字段规范区开始
#                        标量字段规范                                   #     # 【第27行】区块标题：标量字段规范（普通文本字段的定义）
# ================================================================== #     # 【第28行】分隔线注释：标量字段规范区结束
                                                                          # 【第29行】空行：分隔注释块与类定义
@dataclass(frozen=True)                                                   # 【第30行】dataclass 装饰器，frozen=True 表示实例创建后不可修改（不可变对象）
class ScalarFieldSpec:                                                    # 【第31行】定义"标量字段规范"类：描述一个普通文本字段的名称、类型、最大长度
    """标量字段规范"""                                                    # 【第32行】类文档字符串
    field_name: str                                                       # 【第33行】字段名，例如 content、title
    datatype: DataType                                                    # 【第34行】字段数据类型，全部用 DataType.VARCHAR
    max_length: Optional[int] = None                                      # 【第35行】最大长度，可选，默认 None（不限制）
                                                                          # 【第36行】空行：分隔类与常量
# 预定义的标量字段（复用）                                                 # 【第37行】注释：下面预先定义好 5 个文本字段，建表时循环复用
_SCALAR_FIELDS: Sequence[ScalarFieldSpec] = (                             # 【第38行】定义常量元组（下划线开头表示内部使用），类型是一组 ScalarFieldSpec
    ScalarFieldSpec(field_name="content", datatype=DataType.VARCHAR, max_length=65535),  # 【第39行】字段 1：切片正文，字符串，最大 65535 字符
    ScalarFieldSpec(field_name="title", datatype=DataType.VARCHAR, max_length=65535),    # 【第40行】字段 2：切片标题，字符串，最大 65535 字符
    ScalarFieldSpec(field_name="parent_title", datatype=DataType.VARCHAR, max_length=65535),  # 【第41行】字段 3：父级标题，字符串，最大 65535 字符
    ScalarFieldSpec(field_name="file_title", datatype=DataType.VARCHAR, max_length=65535),   # 【第42行】字段 4：文档标题（不含扩展名），字符串
    ScalarFieldSpec(field_name="item_name", datatype=DataType.VARCHAR, max_length=65535),    # 【第43行】字段 5：商品名（上游识别结果），字符串
)                                                                         # 【第44行】元组结束
                                                                          # 【第45行】空行：分隔常量与分隔注释
                                                                          # 【第46行】空行：分隔
# ================================================================== #     # 【第47行】分隔线注释：Schema 建造者区开始
#                        建造者：Schema 构建                           #     # 【第48行】区块标题：Schema 建造者
# ================================================================== #     # 【第49行】分隔线注释：Schema 建造者区结束
                                                                          # 【第50行】空行：分隔注释块与类定义
class _MilvusSchemaBuilder:                                               # 【第51行】建造者 1：专门负责构建 Milvus 集合的表结构（Schema）
    """职责：专门负责构建约束"""                                          # 【第52行】类文档字符串：职责是构建字段约束
                                                                          # 【第53行】空行：分隔文档字符串与方法
    @staticmethod                                                         # 【第54行】静态方法装饰器：无需实例化类，可直接用类名调用
    def build(client: MilvusClient, dim: int) -> CollectionSchema:        # 【第55行】构建 Schema；入参是 Milvus 客户端和向量维度，返回 CollectionSchema
        logger.info("开始构建约束(schema)...")                             # 【第56行】打印开始构建 Schema 的日志
                                                                          # 【第57行】空行：分隔日志与构建
        # 1. 构建约束对象(动态映射)                                        # 【第58行】步骤注释：创建 Schema 并开启动态字段
        schema = client.create_schema(enable_dynamic_field=True)           # 【第59行】创建 Schema；enable_dynamic_field=True 允许 chunk 里未声明的字段也自动入库
                                                                          # 【第60行】空行：分隔步骤
        # 2. 构建主键字段约束                                              # 【第61行】步骤注释：定义自增主键
        schema.add_field(                                                 # 【第62行】添加主键字段；括号未闭合
            field_name="chunk_id",                                        # 【第63行】主键字段名 chunk_id
            datatype=DataType.INT64,                                      # 【第64行】主键类型为 64 位整数
            is_primary=True,                                              # 【第65行】声明为主键
            auto_id=True                                                  # 【第66行】由 Milvus 自动分配 ID，插入时不需要手动传
        )                                                                 # 【第67行】主键字段添加结束
                                                                          # 【第68行】空行：分隔步骤
        # 3. 构建向量字段约束                                              # 【第69行】步骤注释：定义稠密和稀疏两个向量字段
        schema.add_field(                                                 # 【第70行】添加稠密向量字段；括号未闭合
            field_name="dense_vector",                                    # 【第71行】字段名 dense_vector
            datatype=DataType.FLOAT_VECTOR,                               # 【第72行】浮点向量类型
            dim=dim                                                       # 【第73行】维度由参数传入（实际取 BGE-M3 的 1024）
        )                                                                 # 【第74行】稠密向量字段添加结束
        schema.add_field(                                                 # 【第75行】添加稀疏向量字段；括号未闭合
            field_name="sparse_vector",                                   # 【第76行】字段名 sparse_vector
            datatype=DataType.SPARSE_FLOAT_VECTOR,                        # 【第77行】稀疏浮点向量类型，无需指定维度
        )                                                                 # 【第78行】稀疏向量字段添加结束
                                                                          # 【第79行】空行：分隔步骤
        # 4. 构建标量字段约束                                              # 【第80行】步骤注释：循环添加 5 个普通文本字段
        for scalar_field in _SCALAR_FIELDS:                               # 【第81行】遍历预定义的 5 个 ScalarFieldSpec
            kwargs: Dict[str, Any] = {                                    # 【第82行】构造关键字参数字典，准备动态传参
                "field_name": scalar_field.field_name,                    # 【第83行】放入字段名
                "datatype": scalar_field.datatype                         # 【第84行】放入数据类型
            }                                                             # 【第85行】字典结束
            if scalar_field.max_length is not None:                       # 【第86行】若定义了最大长度
                kwargs['max_length'] = scalar_field.max_length            # 【第87行】把 max_length 补进参数字典
            schema.add_field(**kwargs)                                    # 【第88行】**kwargs 把字典展开为关键字参数传给 add_field
                                                                          # 【第89行】空行：分隔循环与日志
        logger.info(f"构建约束(schema)完成...")                            # 【第90行】打印 Schema 构建完成日志
        return schema                                                     # 【第91行】返回构建好的 Schema 对象
                                                                          # 【第92行】空行：分隔类
                                                                          # 【第93行】空行：分隔
# ================================================================== #     # 【第94行】分隔线注释：索引建造者区开始
#                        建造者：索引构建                               #     # 【第95行】区块标题：索引建造者
# ================================================================== #     # 【第96行】分隔线注释：索引建造者区结束
                                                                          # 【第97行】空行：分隔注释块与类定义
class _MilvusIndexBuilder:                                                # 【第98行】建造者 2：专门负责构建 Milvus 向量索引
    """职责：负责处理Milvus的索引"""                                       # 【第99行】类文档字符串
                                                                          # 【第100行】空行：分隔文档字符串与方法
    @staticmethod                                                         # 【第101行】静态方法装饰器
    def build(client: MilvusClient, collection_name: str):                # 【第102行】构建索引参数；入参是客户端和集合名
        logger.info(f"开始构建集合 {collection_name} 索引...")             # 【第103行】打印开始构建索引的日志
                                                                          # 【第104行】空行：分隔日志与构建
        index = client.prepare_index_params(collection_name=collection_name)  # 【第105行】创建索引参数对象，并绑定集合名
                                                                          # 【第106行】空行：分隔步骤
        # 稠密向量索引                                                     # 【第107行】步骤注释：给稠密向量建索引
        index.add_index(                                                  # 【第108行】添加稠密向量索引；括号未闭合
            field_name="dense_vector",                                    # 【第109行】目标字段 dense_vector
            index_name="dense_vector_index",                              # 【第110行】索引名
            index_type="AUTOINDEX",                                       # 【第111行】AUTOINDEX：由 Milvus 自动选择索引类型
            metric_type="COSINE"                                          # 【第112行】余弦相似度，衡量向量方向接近程度
        )                                                                 # 【第113行】稠密索引添加结束
                                                                          # 【第114行】空行：分隔两种索引
        # 稀疏向量索引                                                     # 【第115行】步骤注释：给稀疏向量建索引
        index.add_index(                                                  # 【第116行】添加稀疏向量索引；括号未闭合
            field_name="sparse_vector",                                   # 【第117行】目标字段 sparse_vector
            index_name="sparse_vector_index",                             # 【第118行】索引名
            index_type="SPARSE_INVERTED_INDEX",                           # 【第119行】倒排索引，适合稀疏高维向量
            metric_type="IP",                                             # 【第120行】内积 IP，稀疏向量的常用度量
        )                                                                 # 【第121行】稀疏索引添加结束
                                                                          # 【第122行】空行：分隔索引定义与日志
        logger.info(f"构建集合 {collection_name} 索引完成...")             # 【第123行】打印索引构建完成日志
        return index                                                      # 【第124行】返回索引参数对象，供 create_collection 使用
                                                                          # 【第125行】空行：分隔类
                                                                          # 【第126行】空行：分隔
# ================================================================== #     # 【第127行】分隔线注释：插入器区开始
#                        插入器：数据插入与回填                          #     # 【第128行】区块标题：插入器
# ================================================================== #     # 【第129行】分隔线注释：插入器区结束
                                                                          # 【第130行】空行：分隔注释块与类定义
class _MilvusInserter:                                                    # 【第131行】建造者 3：负责把切片写入 Milvus 并回填主键
    """职责：将数据插入到Milvus 以及 回填chunk_id"""                       # 【第132行】类文档字符串
                                                                          # 【第133行】空行：分隔文档字符串与构造函数
    def __init__(self, client: MilvusClient, collection_name: str):       # 【第134行】构造函数：保存客户端与目标集合名
        self._client = client                                             # 【第135行】保存 Milvus 客户端实例
        self._collection_name = collection_name                           # 【第136行】保存集合名
                                                                          # 【第137行】空行：分隔方法
    def insert(self, chunks: List[Dict[str, Any]]) -> List[dict[str, Any]]:  # 【第138行】插入方法：入参是切片列表，返回回填了 chunk_id 的切片列表
        logger.info(f"开始插入{len(chunks)}块到Milvus...")                 # 【第139行】打印待插入数量
                                                                          # 【第140行】空行：分隔日志与插入
        inserted_result = self._client.insert(                            # 【第141行】调用 Milvus 插入；括号未闭合
            collection_name=self._collection_name,                       # 【第142行】指定目标集合
            data=chunks                                                   # 【第143行】直接把切片字典列表作为数据传入
        )                                                                 # 【第144行】插入结束，返回结果字典（含 insert_count 和 ids）
        inserted_count = inserted_result.get('insert_count')              # 【第145行】取出成功插入的条数
        ids = inserted_result.get('ids')                                  # 【第146行】取出 Milvus 自动生成的 chunk_id 列表
                                                                          # 【第147行】空行：分隔取值与回填
        self._fill_chunk_ids(chunks, ids)                                 # 【第148行】把生成的 id 按序回填到每个切片
        logger.info(f"完成插入{inserted_count}记录,并且回填chunk_id到chunk中")  # 【第149行】打印插入完成与回填日志
        return chunks                                                     # 【第150行】返回已回填 chunk_id 的切片列表
                                                                          # 【第151行】空行：分隔方法
    def _fill_chunk_ids(self, chunks: List[Dict[str, Any]], ids: List[Any]):  # 【第152行】内部方法：一一配对回填主键
        for chunk, id in zip(chunks, ids):                                # 【第153行】zip 把切片与 id 按位置一一配对
            chunk["chunk_id"] = id                                        # 【第154行】给切片新增 chunk_id 字段（原地修改字典）
                                                                          # 【第155行】空行：分隔类
                                                                          # 【第156行】空行：分隔
# ================================================================== #     # 【第157行】分隔线注释：门面主节点区开始
#                        门面：主节点                                   #     # 【第158行】区块标题：门面主节点
# ================================================================== #     # 【第159行】分隔线注释：门面主节点区结束
                                                                          # 【第160行】空行：分隔注释块与类定义
class ImportMilvusNode(BaseNode):                                         # 【第161行】门面主节点类，继承 BaseNode，获得 config/logger/__call__
    """                                                                   # 【第162行】类文档字符串开始
    向量数据入库节点（门面角色）                                            # 【第163行】说明本类是门面角色
                                                                          # 【第164行】空行：文档字符串段落分隔
    协调 Schema 构建、索引构建、数据插入                                    # 【第165行】说明职责：协调三个建造者
    """                                                                   # 【第166行】类文档字符串结束
                                                                          # 【第167行】空行：分隔文档字符串与类属性
    name = "import_milvus_node"                                           # 【第168行】节点名称，日志与任务追踪用（主图 key 同名）
                                                                          # 【第169行】空行：分隔类属性与方法
    def process(self, state: ImportGraphState) -> ImportGraphState:        # 【第170行】核心处理方法，LangGraph 调用本节点时最终执行
        # 1. 参数校验                                                     # 【第171行】步骤注释：筛出有效带向量切片并取维度
        validated_chunks, dim, config = self._validate_get_inputs(state)   # 【第172行】调用校验方法，取回有效切片、向量维度、配置对象
                                                                          # 【第173行】空行：分隔步骤
        # 2. 获取milvus客户端                                              # 【第174行】步骤注释：连接 Milvus
        milvus_client = get_milvus_client()                               # 【第175行】通过封装函数取 Milvus 客户端单例（按 MILVUS_URL）
                                                                          # 【第176行】空行：分隔获取与判空
        if milvus_client is None:                                         # 【第177行】若客户端为 None（容错分支）
            return state                                                  # 【第178行】直接原样返回，不入库
                                                                          # 【第179行】空行：分隔步骤
        # 3. 获取集合名字                                                  # 【第180行】步骤注释：从配置读目标集合名
        collection = getattr(config, 'chunks_collection')                 # 【第181行】读取 chunks_collection，对应 .env 的 CHUNKS_COLLECTION=kb_chunks_v1
                                                                          # 【第182行】空行：分隔步骤
        # 4. 确保集合存在                                                  # 【第183行】步骤注释：必要时删除旧集合并重建
        self._ensure_has_collection(milvus_client, collection, dim)        # 【第184行】调用确保集合存在的方法（默认 delete_flag=True，会先删旧集合）
                                                                          # 【第185行】空行：分隔步骤
        # 5. 插入                                                         # 【第186行】步骤注释：创建插入器并执行插入
        inserter = _MilvusInserter(client=milvus_client, collection_name=collection)  # 【第187行】实例化插入器，传入客户端与集合名
        final_chunks = inserter.insert(chunks=validated_chunks)            # 【第188行】执行插入，并拿到回填了 chunk_id 的切片
                                                                          # 【第189行】空行：分隔步骤
        # 6. 更新state                                                     # 【第190行】步骤注释：把结果写回状态
        state['chunks'] = final_chunks                                    # 【第191行】用带 chunk_id 的切片列表覆盖 state['chunks']
                                                                          # 【第192行】空行：分隔 return
        return state                                                      # 【第193行】返回状态，主图下一个节点是 END（流程结束）
                                                                          # 【第194行】空行：分隔方法
    def _validate_get_inputs(self, state: ImportGraphState)-> Tuple[List,int,ImportConfig]:  # 【第195行】内部校验方法，返回（有效切片、维度、配置）
        """参数校验"""                                                     # 【第196行】方法文档字符串
        self.log_step("step1", "参数校验")                                 # 【第197行】调用基类 log_step 打 step1 日志
                                                                          # 【第198行】空行：分隔日志与取值
        config = get_config()                                             # 【第199行】获取全局配置单例
        chunks = state.get('chunks')                                      # 【第200行】从状态取切片列表
                                                                          # 【第201行】空行：分隔取值与判空
        if not chunks:                                                    # 【第202行】切片为空则报错
            raise ValidationError("待入库的切块chunk不存在", self.name)     # 【第203行】抛出校验异常并带节点名
                                                                          # 【第204行】空行：分隔步骤
        validated_chunks = []                                             # 【第205行】存放同时具备两种向量的有效切片
        for chunk in chunks:                                              # 【第206行】遍历所有切片
            if chunk.get('dense_vector') and chunk.get('sparse_vector'):  # 【第207行】稠密与稀疏向量都必须存在且非空
                validated_chunks.append(chunk)                            # 【第208行】合格则加入有效列表
            else:                                                         # 【第209行】否则视为无效
                self.logger.error("待入库的切块chunk的混合向量不存在")      # 【第210行】记录错误日志，跳过该切片（不中断）
                                                                          # 【第211行】空行：分隔循环与判空
        if not validated_chunks:                                          # 【第212行】若一条有效切片都没有
            raise ValidationError("入库的chunk都无效", self.name)          # 【第213行】抛出校验异常
                                                                          # 【第214行】空行：分隔判空与维度计算
        dim = len(validated_chunks[0].get('dense_vector'))                # 【第215行】取第一条有效切片的稠密向量长度作为维度（实际 1024）
        self.logger.info(f"导入Milvus向量数据库的有效块：{len(validated_chunks)},且chunk的向量维度{dim}")  # 【第216行】打印有效块数与维度
                                                                          # 【第217行】空行：分隔 return
        return validated_chunks, dim, config                              # 【第218行】返回三元组
                                                                          # 【第219行】空行：分隔方法
    def _ensure_has_collection(self, milvus_client: MilvusClient, collection_name: str,  # 【第220行】内部方法：确保集合存在；括号未闭合
                               dim: int, delete_flag: bool = True):       # 【第221行】参数 dim 为向量维度、delete_flag 默认 True 表示先删后建
        """确保集合存在"""                                                 # 【第222行】方法文档字符串
        self.log_step("step2", f"准备集合 {collection_name} 创建")         # 【第223行】打 step2 日志
                                                                          # 【第224行】空行：分隔日志与删除逻辑
        if delete_flag and milvus_client.has_collection(collection_name=collection_name):  # 【第225行】若允许删除且集合已存在
            self.logger.info(f"Milvus中的集合 {collection_name}已被删除")  # 【第226行】打印删除日志
            milvus_client.drop_collection(collection_name=collection_name)  # 【第227行】删除旧集合（会清空其全部数据！）
                                                                          # 【第228行】空行：分隔删除与创建
        if milvus_client.has_collection(collection_name=collection_name): # 【第229行】再次检查：若仍存在（delete_flag=False 的情况）
            return                                                        # 【第230行】直接返回，不重复创建
                                                                          # 【第231行】空行：分隔检查与构建
        schema = _MilvusSchemaBuilder.build(milvus_client, dim)           # 【第232行】调用建造者 1 构建表结构
        index = _MilvusIndexBuilder.build(milvus_client, collection_name) # 【第233行】调用建造者 2 构建索引参数
                                                                          # 【第234行】空行：分隔构建与创建
        milvus_client.create_collection(                                  # 【第235行】真正创建集合；括号未闭合
            collection_name=collection_name,                              # 【第236行】集合名，例如 kb_chunks_v1
            schema=schema,                                                # 【第237行】传入建好的表结构
            index_params=index                                            # 【第238行】传入建好的索引参数
        )                                                                 # 【第239行】创建结束（无 return，靠副作用生效）
from pathlib import Path
import json

def _cli_main() -> None:
    setup_logging()

    temp_dir = Path(r"C:\agent\尚硅谷\11.项目掌柜智库\3.代码\初始化\shopkeeper_brain\knowledge\processor\import_process\temp_dir\split_backup")

    input_path = temp_dir / "chunks_vector.json"
    output_path = temp_dir / "chunks_vector_ids.json"

    if not input_path.exists():
        logger.error(f"找不到输入文件: {input_path}")
        return

    with open(input_path, "r", encoding="utf-8") as fh:
        content = json.load(fh)

    state: ImportGraphState = {
        "chunks": content.get("chunks", [])
    }

    import_milvus = ImportMilvusNode()
    result_state = import_milvus.process(state)

    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(result_state, fh, ensure_ascii=False, indent=4)

    logger.info(f"备份临时文件{output_path}成功")


if __name__ == "__main__":
    _cli_main()