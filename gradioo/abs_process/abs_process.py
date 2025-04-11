from abc import ABC, abstractmethod


class AbstractProcess(ABC):

    def __init__(self):
        """
        The above function is a Python constructor that doesn't do anything.
        """
        pass

    @abstractmethod
    def _pre_process(self, input, **kwargs):
        """
        The function `_pre_process` is a placeholder method that raises a `NotImplementedError`.
        
        :param input: The `_pre_process` method is a placeholder method that raises a
        `NotImplementedError`, indicating that it needs to be implemented in a subclass. The method
        takes `input` as a parameter, which is likely the data or input that needs to be processed in
        some way. The `**kwargs`
        """
        raise NotImplementedError

    @abstractmethod
    def _main_process(self, input, **kwargs):
        """
        The `_main_process` function raises a `NotImplementedError` and does not have any
        implementation.
        
        :param input: The `_main_process` method in the code snippet you provided is raising a
        `NotImplementedError`, which means that this method is intended to be overridden in a subclass.
        The method takes `input` as a parameter, but the implementation of this method is not provided
        in the snippet
        """
        raise NotImplementedError

    @abstractmethod
    def _post_process(self, input, **kwargs):
        """
        The function `_post_process` is not implemented and raises a `NotImplementedError`.
        
        :param input: The `input` parameter in the `_post_process` method likely refers to the data or
        input that the method will process or operate on. This parameter is expected to be passed to the
        method when it is called, and the method will perform some post-processing operations on this
        input data
        """
        raise NotImplementedError

    def process(self, input, **kwargs):
        """
        The function `process` takes an input, performs pre-processing, main processing, and
        post-processing on it, and then returns the result.
        
        :param input: The `input` parameter in the `process` method is the data or information that will
        be processed by the three internal methods `_pre_process`, `_main_process`, and `_post_process`.
        This data could be in any format depending on the specific requirements of your application or
        system. You can pass any
        :return: The `process` method is returning the result after going through three processing
        steps: `_pre_process`, `_main_process`, and `_post_process`. The final result after all these
        processing steps is being returned.
        """
        res = self._pre_process(input, **kwargs)
        res = self._main_process(res, **kwargs)
        res = self._post_process(res, **kwargs)
        return res
